"""PDF statements through the ImportService: second source for CSV bookings, new bookings where
the statement has more, balances for the reconciliation, statement numbers, refusals."""
import itertools

from banking.bank_files import CAMT_HEADER, camt_row, write_sparkasse
from banking.pdf.invented_statement import GIRO, InventedStatement
from banking.pdf.statement_pdf_writer import StatementPdfWriter
from finanzanalyse.banking.import_service import ImportService
from finanzanalyse.banking.importer_catalog import ImporterCatalog
from finanzanalyse.banking.pdf.sparkasse_pdf_importer import SparkassePdfImporter
from finanzanalyse.banking.status_service import StatusService
from finanzanalyse.core.config import Config
from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_runner import MigrationRunner
from support.scratch_dirs import TempDirTestCase

CONTENT = ("booking_date", "amount_cents", "value_date", "booking_text", "purpose", "counterparty_name",
           "creditor_id", "source", "dedup_key")


class CatalogWithPdf(ImporterCatalog):
    # independent of whether the shared catalog lists the PDF importer already
    IMPORTERS = tuple(c for c in ImporterCatalog.IMPORTERS if c is not SparkassePdfImporter) + (SparkassePdfImporter,)


class PdfImportCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.files = self.tmp / "dateien"
        self.files.mkdir()
        self.open()

    def open(self):
        self.data_dir = DataDir(self.tmp / f"daten{len(list(self.tmp.glob('daten*')))}")
        self.data_dir.create()
        Config().save(self.data_dir.settings_path)
        self.db = Database(self.data_dir.db_path)
        self.addCleanup(self.db.close)
        MigrationRunner(self.db).migrate()
        self.service = ImportService(self.db, self.data_dir, CatalogWithPdf())

    def bookings(self):
        return sorted(tuple(r) for r in self.db.query(f"SELECT {', '.join(CONTENT)} FROM bank_transaction"))

    def august(self, closing="45,94+"):
        s = InventedStatement.giro_a(8, 2020).opening("31.07.2020", "100,00+", 7)
        s.booking_a("03.08.2020", "03.08.2020", "Kartenzahlung", "12,50-", "Laden Muster//Musterstadt/DE")
        s.booking_a("03.08.2020", "03.08.2020", "Kartenzahlung", "12,50-", "Backhaus Beispiel//Musterstadt/DE")
        s.booking_a("04.08.2020", "04.08.2020", "Basislastschrift", "29,06-", "Verein Beispiel Beitrag",
                    "Gläubiger-ID: DE98ZZZ09999999999")
        return s.closing("31.08.2020", closing).write(self.files / "Konto_4711-Auszug_2020_0008.pdf")

    def csv(self):
        return write_sparkasse(self.files / "umsatz.CSV", CAMT_HEADER, [
            camt_row("04.08.20", "-29,06", text="BASISLASTSCHRIFT", purpose="Beitrag ", name="Verein Beispiel"),
            camt_row("03.08.20", "-12,50", purpose="Laden Muster ", name="Laden Muster")])


class SecondSourceTest(PdfImportCase):
    def test_statement_attaches_to_csv_bookings_and_adds_what_the_csv_lacks(self):
        self.service.import_file(self.csv())
        result = self.service.import_file(self.august())
        self.assertEqual((result.rows, result.new, result.known, result.balances), (3, 1, 2, 2))
        rows = self.bookings()
        self.assertEqual(len(rows), 3)
        by_text = {r[4]: r for r in rows}
        self.assertEqual(by_text["Laden Muster"][3], "KARTENZAHLUNG", "the CSV content wins over the PDF")
        self.assertEqual(by_text["Backhaus Beispiel//Musterstadt/DE"][7:], ("pdf", "v1:2020-08-03:-1250:1"),
                         "this booking of the group exists only in the statement; the slot follows the canonical "
                         "order of the group (text), not the order of arrival")
        self.assertEqual(by_text["Beitrag"][6], "DE98ZZZ09999999999", "the PDF fills a field the CSV lacks")
        sources = self.db.query("SELECT s.match_kind, f.format FROM transaction_source s "
                                "JOIN import_file f ON f.id = s.import_file_id ORDER BY 2, 1")
        self.assertEqual([tuple(r) for r in sources],
                         [("new", "sparkasse_camt_csv"), ("new", "sparkasse_camt_csv"), ("new", "sparkasse_pdf_statement"),
                          ("same_amount", "sparkasse_pdf_statement"), ("same_amount", "sparkasse_pdf_statement")])

    def test_order_of_csv_and_statement_does_not_matter(self):
        results = set()
        for n, order in enumerate(itertools.permutations(["csv", "august"])):
            if n:
                self.open()
            for name in order:
                self.service.import_file(getattr(self, name)())
            results.add(tuple(self.bookings()))
        self.assertEqual(len(results), 1)

    def test_statement_is_archived_and_numbered(self):
        result = self.service.import_file(self.august())
        self.assertEqual(result.stored_path, "bank/sparkasse/4711/2020-08_auszug_2020-08-01_2020-08-31.pdf")
        self.assertEqual((self.data_dir.root / result.stored_path).read_bytes(), self.august().read_bytes())
        row = self.db.query_one("SELECT format, statement_year, statement_no, period_start, period_end FROM import_file")
        self.assertEqual(tuple(row), ("sparkasse_pdf_statement", 2020, 8, "2020-08-01", "2020-08-31"))
        self.assertEqual(self.service.import_file(self.august()).status, "bereits importiert")


class BalancesTest(PdfImportCase):
    def statement(self, number, opening, closing, *bookings):
        s = InventedStatement.giro_b(number, 2021).opening(opening[0], opening[1], number - 1)
        for day, amount in bookings:
            s.booking_b(day, "Kartenzahlung", amount, "Laden Muster//Musterstadt/DE")
        return s.closing(closing[0], closing[1]).write(self.files / f"auszug_{number}.pdf")

    def test_missing_statement_number_is_reported(self):
        self.service.import_file(self.statement(3, ("26.02.2021", "90,00"), ("31.03.2021", "90,00")))
        self.service.import_file(self.statement(5, ("30.04.2021", "70,00"), ("31.05.2021", "70,00")))
        status = StatusService(self.db).accounts()[0]
        self.assertEqual(self.db.query_one("SELECT count(*) FROM balance_checkpoint")[0], 4)
        self.assertEqual(status.missing_statements, ["4/2021"])
        self.assertTrue(status.reconciliation.deviates, "70,00 at the end of April after 90,00 at the end of March, "
                                                        "no booking between: the missing statement shows")

    def test_statements_reconcile_to_the_cent(self):
        self.service.import_file(self.statement(2, ("29.01.2021", "100,00"), ("26.02.2021", "90,00"),
                                                ("01.02.2021", "-10,00")))
        self.service.import_file(self.statement(3, ("26.02.2021", "90,00"), ("31.03.2021", "70,00"),
                                                ("01.03.2021", "-10,00"), ("01.03.2021", "-10,00")))
        status = StatusService(self.db).accounts()[0]
        self.assertEqual((status.reconciliation.state, len(status.reconciliation.steps)), ("ok", 2))
        self.assertEqual(status.missing_statements, [])
        self.assertEqual(status.bookings, 3, "two statements each listing one booking of a group add up")


class RefusalTest(PdfImportCase):
    def test_statement_that_does_not_add_up_imports_nothing(self):
        result = self.service.try_import(self.august(closing="45,95+"))
        self.assertEqual(result.status, "abgelehnt")
        self.assertIn("Differenz -0,01", result.reason)
        self.assertEqual((self.db.query_one("SELECT count(*) FROM bank_transaction")[0],
                          self.db.query_one("SELECT count(*) FROM import_file")[0]), (0, 0))
        self.assertEqual(list(self.data_dir.bank.rglob("*.pdf")), [])

    def test_bank_letter_is_skipped_with_a_clear_message(self):
        path = StatementPdfWriter().write(self.files / "Information.pdf", [[(68.0, 100.0, "Neue Preise")]])
        result = self.service.try_import(path)
        self.assertEqual((result.status, result.ok), ("übersprungen", True), "no bank file is not a failure")
        self.assertIn("kein Kontoauszug", result.reason)
        self.assertIn("übersprungen", result.reason)

    def test_iban_of_the_statement_is_recorded(self):
        self.service.import_file(self.august())
        self.assertEqual(tuple(self.db.query_one("SELECT iban, kind FROM account")), (GIRO, "giro"))
