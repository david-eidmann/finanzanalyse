"""Interest and principal of every loan instalment (docs/banking.md, "Darlehen"): which figure comes
from where, what cannot be split, what contradicts itself - and migration 0101 on old rows."""
import shutil
import unittest

from banking.bank_files import CAMT_HEADER, GIRO, LOAN, camt_row, write_sparkasse
from banking.import_case import ImportCase
from finanzanalyse.banking.account_identity import AccountIdentity
from finanzanalyse.banking.loan_payment_deriver import LoanPaymentDeriver
from finanzanalyse.banking.loan_split import LoanSplit
from finanzanalyse.banking.repository import BankingRepository
from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_runner import DEFAULT_DIR, MigrationRunner
from support.scratch_dirs import TempDirTestCase

DAY = "2026-09-30"
PURPOSE = "ReNr. 1 Darl.-Leistung 990011 Für 01.09.2026 - 30.09.2026"


def booking(id_, amount, text="GUTSCHRIFT", purpose="", day=DAY):
    return {"id": id_, "booking_date": day, "amount_cents": amount, "booking_text": text, "purpose": purpose}


def interest(id_, amount, text="DARLEHENSZINSEN", purpose="Darlehenszins", day=DAY):
    return booking(id_, amount, text, purpose, day)


class DeriveTest(unittest.TestCase):
    def derive(self, *bookings):
        return LoanPaymentDeriver(_NoDb()).derive(list(bookings))

    def one(self, *bookings):
        result, splits = self.derive(*bookings)
        self.assertEqual((result.instalments, result.split, result.unsplit), (1, 1, []))
        return result, splits[0]

    def test_interest_from_the_text(self):
        result, split = self.one(booking(1, 100000, purpose=f"{PURPOSE} Zinsen 20,00 Saldo: 5.000,00-"))
        self.assertEqual(split, LoanSplit(1, "2026-09-01", "2026-09-30", 98000, 2000, "difference", "text"))
        self.assertEqual(result.findings, [])
        self.assertEqual(dict(result.sources), {"interest:text": 1, "principal:difference": 1})

    def test_principal_from_the_text(self):
        _, split = self.one(booking(1, 100000, purpose=f"{PURPOSE} Tilgung 980,00"))
        self.assertEqual((split.principal_cents, split.interest_cents, split.principal_source, split.interest_source),
                         (98000, 2000, "text", "difference"))
        self.assertIsNone(split.interest_transaction_id)

    def test_balance_only_takes_the_interest_debit_of_the_same_day(self):
        _, split = self.one(interest(7, -2500, day="2026-09-29"), interest(8, -2000),
                            booking(1, 100000, purpose=f"{PURPOSE} Saldo: 5.000,00-"))
        self.assertEqual((split.principal_cents, split.interest_cents, split.principal_source, split.interest_source,
                          split.interest_transaction_id), (98000, 2000, "difference", "interest_booking", 8))

    def test_pdf_statement_texts(self):
        """the PDF statement names instalment and interest in the booking text, not in the purpose"""
        _, split = self.one(booking(1, 100000, text="Darlehensleistung", purpose="Konto 990011"),
                            booking(2, -2000, text="Darlehenszins", purpose=""))
        self.assertEqual((split.principal_cents, split.interest_cents, split.interest_transaction_id, split.period_start),
                         (98000, 2000, 2, None))

    def test_an_instalment_of_interest_only(self):
        _, split = self.one(booking(1, 2000, purpose=PURPOSE + " Saldo: 5.000,00-"), interest(2, -2000))
        self.assertEqual((split.principal_cents, split.interest_cents), (0, 2000))
        result, split = self.one(booking(1, 2000, purpose=f"{PURPOSE} Tilgung 0,00 Zinsen 20,00"))
        self.assertEqual((split.principal_cents, split.principal_source, result.findings), (0, "text", []))

    def test_two_interest_debits_without_text_leave_it_unsplit(self):
        result, splits = self.derive(booking(1, 100000, purpose=PURPOSE + " Saldo: 5.000,00-"),
                                     interest(2, -1000), interest(3, -1000))
        self.assertEqual((result.instalments, result.split, splits), (1, 0, []))
        self.assertEqual(result.unsplit, [{"transaction_id": 1, "booking_date": DAY,
                                           "reason": "2 Zinsbuchungen am selben Tag, Text nennt weder Zinsen noch Tilgung"}])
        result, _ = self.derive(booking(1, 100000, text="Darlehensleistung"))
        self.assertIn("keine Zinsbuchung am selben Tag", result.unsplit[0]["reason"])

    def test_text_and_interest_debit_contradict(self):
        result, split = self.one(booking(1, 100000, purpose=f"{PURPOSE} Zinsen 20,00"), interest(2, -2100))
        self.assertEqual((split.interest_cents, split.interest_source, split.interest_transaction_id), (2000, "text", None))
        self.assertEqual(len(result.findings), 1)
        self.assertIn("Zinsbuchung 21,00", result.findings[0])

    def test_text_figures_that_do_not_add_up(self):
        result, _ = self.one(booking(1, 100000, purpose=f"{PURPOSE} Tilgung 970,00 Zinsen 20,00"))
        self.assertEqual(len(result.findings), 1)
        self.assertIn("≠ Rate", result.findings[0])

    def test_interest_larger_than_the_instalment(self):
        result, split = self.one(booking(1, 1000, purpose=PURPOSE + " Saldo: 1,00-"), interest(2, -2000))
        self.assertEqual(split.principal_cents, -1000)
        self.assertIn("größer als die Rate", result.findings[0])

    def test_debits_and_other_credits_are_no_instalments(self):
        result, splits = self.derive(interest(2, -2000), booking(3, 5000, purpose="Sondertilgung"))
        self.assertEqual((result.instalments, splits), (0, []))


class _NoDb:
    """derive() needs no database; the repository is only built"""
    def query(self, *args):
        raise AssertionError("derive must not query")


class RebuildTest(ImportCase):
    def loan_file(self, name, rows):
        return write_sparkasse(self.files / name, CAMT_HEADER, [
            camt_row(day, amount, text=text, purpose=purpose, account=LOAN, iban=GIRO) for day, amount, text, purpose in rows])

    def test_the_import_rebuilds_loan_payment_of_the_account(self):
        path = self.loan_file("darlehen.CSV", [
            ("30.10.26", "-19,00", "DARLEHENSZINSEN", "Darlehenszins"),
            ("30.10.26", "1000,00", "GUTSCHRIFT", "ReNr. 2 Darl.-Leistung 990011 Für 01.10.2026 - 30.10.2026 Saldo: 4.000,00-"),
            ("30.09.26", "-20,00", "DARLEHENSZINSEN", "Darlehenszins"),
            ("30.09.26", "1000,00", "GUTSCHRIFT", f"{PURPOSE} Tilgung 980,00")])
        result = self.service.import_file(path)
        self.assertEqual(result.warnings, [])
        rows = [tuple(r) for r in self.db.query(
            "SELECT t.booking_date, p.principal_cents, p.interest_cents, p.principal_source, p.interest_source, "
            "i.booking_date FROM loan_payment p JOIN bank_transaction t ON t.id = p.transaction_id "
            "LEFT JOIN bank_transaction i ON i.id = p.interest_transaction_id ORDER BY 1")]
        self.assertEqual(rows, [(DAY, 98000, 2000, "text", "interest_booking", DAY),
                                ("2026-10-30", 98100, 1900, "difference", "interest_booking", "2026-10-30")])
        self.db.execute("DELETE FROM loan_payment")
        with self.db.transaction():
            derived = LoanPaymentDeriver(self.db).rebuild()
        self.assertEqual((derived.instalments, derived.split, self.count("loan_payment")), (2, 2, 2))

    def test_the_import_reports_an_instalment_it_cannot_split(self):
        path = self.loan_file("darlehen.CSV", [
            ("30.09.26", "-10,00", "DARLEHENSZINSEN", "Darlehenszins"),
            ("30.09.26", "-10,00", "DARLEHENSZINSEN", "Darlehenszins Nachtrag"),
            ("30.09.26", "1000,00", "GUTSCHRIFT", f"{PURPOSE} Saldo: 4.000,00-")])
        result = self.service.import_file(path)
        self.assertEqual(self.count("loan_payment"), 0)
        self.assertEqual(len(result.warnings), 1, result.warnings)
        self.assertIn("nicht in Zinsen und Tilgung aufteilbar: 2 Zinsbuchungen am selben Tag", result.warnings[0])


class MigrationTest(TempDirTestCase):
    def test_0101_marks_old_rows_as_text(self):
        old_dir = self.tmp / "migrations"
        old_dir.mkdir()
        for name in ("0001_core_tables.sql", "0100_banking_loan.sql"):
            shutil.copy(DEFAULT_DIR / name, old_dir / name)
        db = Database(self.tmp / "finanz.db")
        self.addCleanup(db.close)
        MigrationRunner(db, old_dir).migrate()
        repo = BankingRepository(db)
        account = repo.insert_account(AccountIdentity("Sparkasse", "990011", "loan"))
        ids = [db.execute("INSERT INTO bank_transaction (account_id, booking_date, amount_cents, source, dedup_key) "
                          "VALUES (?, ?, 100000, 'manual', ?)", (account, f"2026-0{m}-30", f"k{m}")).lastrowid
               for m in (7, 8, 9)]
        db.executemany("INSERT INTO loan_payment (transaction_id, period_start, period_end, principal_cents, "
                       "interest_cents) VALUES (?, ?, ?, ?, ?)",
                       [(ids[0], "2026-07-01", "2026-07-31", 98000, 2000), (ids[1], None, None, 98000, None),
                        (ids[2], None, None, None, 2000)])
        MigrationRunner(db).migrate()
        self.assertEqual([tuple(r) for r in db.query(
            "SELECT transaction_id, period_start, principal_cents, interest_cents, principal_source, interest_source, "
            "interest_transaction_id FROM loan_payment ORDER BY 1")],
            [(ids[0], "2026-07-01", 98000, 2000, "text", "text", None), (ids[1], None, 98000, None, "text", None, None),
             (ids[2], None, None, 2000, None, "text", None)])
        self.assertEqual(db.integrity_problems(), [])
        self.assertEqual(db.query("PRAGMA foreign_key_check"), [])
        self.assertIn("booking_acknowledgement", db.table_names())
