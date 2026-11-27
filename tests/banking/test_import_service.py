import itertools
import sqlite3

from banking.bank_files import (CAMT_HEADER, GIRO, GIRO_OLD, LOAN, SHORT_HEADER, camt_row, short_row,
                                write_sparkasse)
from banking.fake_statement_importer import write_statement
from banking.import_case import ImportCase
from finanzanalyse.banking.bank_file_error import BankFileError
from finanzanalyse.banking.booking_matcher import BookingMatcher
from finanzanalyse.banking.dedup_key import DedupKey
from finanzanalyse.banking.inbox_import import InboxImport
from finanzanalyse.banking.parsed_booking import ParsedBooking


class IdempotenceTest(ImportCase):
    def test_same_file_twice_changes_nothing(self):
        path = write_sparkasse(self.files / "umsatz.CSV", CAMT_HEADER,
                               [camt_row("02.01.25", "-1,00"), camt_row("03.01.25", "-2,00", info="Umsatz vorgemerkt")])
        first = self.service.import_file(path)
        self.assertEqual((first.status, first.new, first.pending, first.account_created), ("importiert", 1, 1, True))
        before = (self.bookings(), self.count("transaction_source"), self.count("import_file"))
        second = self.service.import_file(path)
        self.assertEqual((second.status, second.new), ("bereits importiert", 0))
        self.assertEqual((self.bookings(), self.count("transaction_source"), self.count("import_file")), before)
        stored = self.data_dir.root / first.stored_path
        self.assertEqual(stored.read_bytes(), path.read_bytes(), "the archive is a byte copy")
        self.assertEqual(first.stored_path, "bank/sparkasse/4711/2025-01-02_2025-01-02_sparkasse_camt_csv.csv")
        stored.unlink()
        self.assertTrue(self.service.import_file(path).archive_restored)
        self.assertTrue(stored.exists())

    def test_overlapping_exports_add_only_the_new_bookings(self):
        old = write_sparkasse(self.files / "alt.CSV", CAMT_HEADER, [
            camt_row("05.01.25", "-5,00"), camt_row("05.01.25", "-5,00"),          # identical twice on one day
            camt_row("04.01.25", "-7,00", purpose="Miete "), camt_row("03.01.25", "-1,00")])
        new = write_sparkasse(self.files / "neu.CSV", CAMT_HEADER, [
            camt_row("06.01.25", "-9,00"),
            camt_row("05.01.25", "-5,00"), camt_row("05.01.25", "-5,00"), camt_row("05.01.25", "-5,00"),  # one more
            camt_row("04.01.25", "-7,00", purpose="Miete Januar ")], kategorie=False)            # text changed
        self.service.import_file(old)
        result = self.service.import_file(new)
        self.assertEqual((result.new, result.same_text, result.same_amount), (2, 2, 1))
        keys = [r[0] for r in self.db.query("SELECT dedup_key FROM bank_transaction ORDER BY dedup_key")]
        self.assertEqual(keys, ["v1:2025-01-03:-100:1", "v1:2025-01-04:-700:1", "v1:2025-01-05:-500:1",
                                "v1:2025-01-05:-500:2", "v1:2025-01-05:-500:3", "v1:2025-01-06:-900:1"])
        sources = self.db.query("SELECT match_kind, count(*) FROM transaction_source GROUP BY 1 ORDER BY 1")
        self.assertEqual([tuple(r) for r in sources], [("new", 6), ("same_amount", 1), ("same_text", 2)])
        self.assertEqual(self.db.query_one("SELECT purpose FROM bank_transaction WHERE amount_cents = -700")[0],
                         "Miete Januar", "the newer export of the same format carries the fields")

    def test_order_of_imports_does_not_matter(self):
        files = [write_sparkasse(self.files / "a.CSV", CAMT_HEADER, [camt_row("05.01.25", "-5,00", purpose="Alt "),
                                                                     camt_row("04.01.25", "-4,00")]),
                 write_sparkasse(self.files / "b.CSV", CAMT_HEADER, [camt_row("06.01.25", "-6,00"),
                                                                     camt_row("05.01.25", "-5,00", purpose="Neu ")]),
                 write_sparkasse(self.files / "c.CSV", SHORT_HEADER, [short_row("05.01.25", "-5,00", purpose="Kurz"),
                                                                      short_row("03.01.25", "-3,00")]),
                 write_statement(self.files / "d.txt", GIRO, 2025, 1, ("31.12.2024", "100,00"), ("31.01.2025", "82,00"),
                                 [("1", "03.01.2025", "-3,00", "Kartenzahlung", "x", "BICFROMPDF"),
                                  ("1", "05.01.2025", "-5,00", "Kartenzahlung", "N eu", "")])]
        results = set()
        for order in itertools.permutations(files):
            self.reset()
            for path in order:
                self.service.import_file(path)
            results.add(tuple(self.bookings()))
        self.assertEqual(len(results), 1, "every order gives the same bookings with the same fields")
        rows = {r[1]: r for r in results.pop()}
        self.assertEqual(rows[-500][5], "Neu", "CSV-CAMT with the later period wins over the others")
        self.assertEqual(rows[-300][10], "csv")


class StatementAgainstCsvTest(ImportCase):
    def test_statement_and_csv_of_the_same_bookings_are_merged(self):
        statement = write_statement(self.files / "auszug.txt", GIRO, 2025, 1, ("31.12.2024", "100,00"),
                                    ("31.01.2025", "88,00"),
                                    [("1", "05.01.2025", "-5,00", "Kartenzahlung", "Laden  Mus terstadt", ""),
                                     ("1", "05.01.2025", "-5,00", "Kartenzahlung", "Backerei", ""),
                                     ("2", "06.01.2025", "-2,00", "Entgelt", "Kontofuehrung", "")])
        csv = write_sparkasse(self.files / "umsatz.CSV", CAMT_HEADER, [
            camt_row("05.01.25", "-5,00", purpose="Baeckerei Mustermann "),
            camt_row("05.01.25", "-5,00", purpose="Laden Musterstadt "),
            camt_row("06.01.25", "-2,00", text="ENTGELTABSCHLUSS", purpose="Kontofuehrung ")])
        first = self.service.import_file(statement)
        self.assertEqual((first.new, first.balances), (3, 2))
        second = self.service.import_file(csv)
        self.assertEqual((second.new, second.same_amount, second.content_updated), (0, 3, 3))
        self.assertEqual(self.count("bank_transaction"), 3)
        pairs = self.db.query("SELECT t.purpose, s.raw, s.source_page FROM transaction_source s "
                              "JOIN bank_transaction t ON t.id = s.transaction_id JOIN import_file f ON f.id = s.import_file_id "
                              "WHERE f.format = 'fake_statement_pdf' ORDER BY s.source_line")
        self.assertEqual([(r[0], r[1].split(";")[4], r[2]) for r in pairs],
                         [("Laden Musterstadt", "Laden  Mus terstadt", 1), ("Baeckerei Mustermann", "Backerei", 1),
                          ("Kontofuehrung", "Kontofuehrung", 2)], "the most similar texts are paired")
        self.assertEqual({r[0] for r in self.db.query("SELECT source FROM bank_transaction")}, {"csv"})
        self.assertEqual(self.db.query_one("SELECT statement_year, statement_no FROM import_file WHERE format = 'fake_statement_pdf'")[:],
                         (2025, 1))


class AccountsAndSafetyTest(ImportCase):
    def test_a_failing_file_leaves_nothing_behind(self):
        path = write_sparkasse(self.files / "kaputt.CSV", CAMT_HEADER, [camt_row("02.01.25", "-1,00"),
                                                                        camt_row("03.01.25", "abc")])
        with self.assertRaises(BankFileError):
            self.service.import_file(path)
        result = self.service.try_import(path)
        self.assertEqual(result.status, "abgelehnt")
        self.assertIn("Zeile 3", result.reason)
        self.assertEqual((self.count("account"), self.count("import_file"), self.count("bank_transaction")), (0, 0, 0))
        self.assertEqual(list(self.data_dir.bank.rglob("*.*")), [])

    def test_a_database_error_removes_the_archive_copy(self):
        path = write_sparkasse(self.files / "ok.CSV", CAMT_HEADER, [camt_row("02.01.25", "-1,00")])
        original = self.service.repo.insert_source

        def broken(*args):
            raise sqlite3.OperationalError("disk I/O error")
        self.service.repo.insert_source = broken
        with self.assertRaises(sqlite3.OperationalError):
            self.service.import_file(path)
        self.service.repo.insert_source = original
        self.assertEqual((self.count("bank_transaction"), list(self.data_dir.bank.rglob("*.*"))), (0, []))
        self.assertEqual(self.service.import_file(path).new, 1)

    def test_new_iban_after_a_merger_is_the_same_account(self):
        self.service.import_file(write_sparkasse(self.files / "alt.CSV", SHORT_HEADER,
                                                 [short_row("02.01.23", "-1,00", account=GIRO_OLD)]))
        self.service.import_file(write_sparkasse(self.files / "neu.CSV", CAMT_HEADER, [camt_row("02.01.25", "-1,00")]))
        self.assertEqual(self.count("account"), 1)
        self.assertEqual(self.db.query_one("SELECT iban FROM account")[0], GIRO, "the newest file's IBAN is current")
        self.assertEqual(self.count("account_iban"), 2)

    def test_transfers_between_own_accounts(self):
        old_loan_iban = "DE" + "00" + GIRO_OLD[4:12] + "0000990011"   # loan under the old bank code
        from finanzanalyse.banking.iban import Iban
        old_loan_iban = Iban.from_german(GIRO_OLD[4:12], "990011")
        self.service.import_file(write_sparkasse(self.files / "alt.CSV", SHORT_HEADER,
                                                 [short_row("02.01.23", "-1,00", account=GIRO_OLD)]))
        self.service.import_file(write_sparkasse(self.files / "giro.CSV", CAMT_HEADER, [
            camt_row("30.01.25", "-100,00", text="EINZUG RATE/ANNUITAET", iban=LOAN),
            camt_row("30.12.24", "-100,00", text="EINZUG RATE/ANNUITAET", iban=old_loan_iban),
            camt_row("20.12.24", "500,00", text="UEBERWEISUNGSGUTSCHRIFT", iban="990011"),
            camt_row("02.01.25", "-1,00")]))
        loan = write_sparkasse(self.files / "darlehen.CSV", CAMT_HEADER, [
            camt_row("30.01.25", "100,00", text="GUTSCHRIFT", purpose="Darl.-Leistung 990011 Tilgung 100,00", account=LOAN, iban=GIRO_OLD),
            camt_row("20.12.24", "-500,00", text="AUFTRAG", account=LOAN, iban="0000004711")])
        result = self.service.import_file(loan)
        self.assertEqual(result.transfers_linked, 5)
        rows = self.db.query("SELECT a.account_number, t.amount_cents, b.account_number FROM bank_transaction t "
                             "JOIN account a ON a.id = t.account_id JOIN account b ON b.id = t.transfer_account_id ORDER BY 2")
        self.assertEqual([tuple(r) for r in rows], [("990011", -50000, "4711"), ("4711", -10000, "990011"),
                                                    ("4711", -10000, "990011"), ("990011", 10000, "4711"),
                                                    ("4711", 50000, "990011")])
        self.assertEqual(self.db.query_one("SELECT principal_cents FROM loan_payment")[0], 10000)

    def test_kind_conflict_is_refused(self):
        self.service.import_file(write_sparkasse(self.files / "g.CSV", CAMT_HEADER, [camt_row("02.01.25", "-1,00", account=LOAN)]))
        loan = write_sparkasse(self.files / "d.CSV", CAMT_HEADER, [camt_row("03.01.25", "-2,00", text="DARLEHENSZINSEN", account=LOAN)])
        with self.assertRaisesRegex(BankFileError, "als 'giro' angelegt"):
            self.service.import_file(loan)

    def test_booking_days_in_the_future_or_before_1990_are_refused(self):
        """a misread year must never become a booking, and a refused file leaves nothing behind"""
        for day, message in (("05.03.99", "liegt in der Zukunft"), ("05.03.1985", "vor 1990")):
            path = write_sparkasse(self.files / f"jahr_{day}.CSV", CAMT_HEADER, [camt_row(day, "-1,00")])
            with self.assertRaisesRegex(BankFileError, message):
                self.service.import_file(path)
            self.assertEqual((self.count("account"), self.count("import_file"), self.count("bank_transaction")),
                             (0, 0, 0))
            self.assertEqual(list(self.data_dir.bank.rglob("*.*")), [])

    def test_loan_export_without_installment_joins_the_loan_account(self):
        """a later loan export without a loan marker (or with only pending rows) is still the loan account"""
        self.service.import_file(write_sparkasse(self.files / "a.CSV", CAMT_HEADER, [
            camt_row("02.01.25", "-2,00", text="DARLEHENSZINSEN", account=LOAN)]))
        self.service.import_file(write_sparkasse(self.files / "b.CSV", CAMT_HEADER, [
            camt_row("03.01.25", "-3,00", account=LOAN)]))
        self.service.import_file(write_sparkasse(self.files / "c.CSV", CAMT_HEADER, [
            camt_row("04.01.25", "-4,00", account=LOAN, info="Umsatz vorgemerkt")]))
        self.assertEqual(self.count("account"), 1)
        self.assertEqual(self.db.query_one("SELECT kind FROM account")[0], "loan")
        self.assertEqual(self.count("bank_transaction"), 2)

    def test_archive_copy_left_by_a_crash_is_reused(self):
        """a crash between archive copy and commit leaves a copy that the next import must reuse, not duplicate"""
        path = write_sparkasse(self.files / "umsatz.CSV", CAMT_HEADER, [camt_row("02.01.25", "-1,00"),
                                                                        camt_row("03.01.25", "-2,00")])
        first = self.service.import_file(path)
        original = (self.data_dir.root / first.stored_path).read_bytes()
        self.db.close()
        for stale in (self.data_dir.db_path, self.data_dir.root / "finanz.db-wal", self.data_dir.root / "finanz.db-shm"):
            if stale.exists():
                stale.unlink()
        self.open()
        result = self.service.import_file(path)
        self.assertEqual((result.status, result.new), ("importiert", 2))
        self.assertEqual(result.stored_path, first.stored_path)
        archived = list(self.data_dir.bank.rglob("*.*"))
        self.assertEqual(len(archived), 1)
        self.assertEqual(archived[0].read_bytes(), original)

    def test_inbox_keeps_a_file_whose_archive_copy_was_changed(self):
        """the inbox file is the last original: it is deleted only when the archive holds identical bytes"""
        path = write_sparkasse(self.files / "umsatz.CSV", CAMT_HEADER, [camt_row("02.01.25", "-1,00")])
        original = path.read_bytes()
        archived = self.data_dir.root / self.service.import_file(path).stored_path
        archived.write_bytes(b"changed")
        inbox_file = self.data_dir.inbox / "umsatz.CSV"
        inbox_file.write_bytes(original)
        with self.assertRaisesRegex(OSError, "weicht"):
            InboxImport(self.data_dir).run(self.service)
        self.assertTrue(inbox_file.exists())
        archived.write_bytes(original)
        results = InboxImport(self.data_dir).run(self.service)
        self.assertEqual([r.status for r in results], ["bereits importiert"])
        self.assertFalse(inbox_file.exists())

    def test_manual_work_keeps_a_booking_alive(self):
        self.service.import_file(write_sparkasse(self.files / "a.CSV", CAMT_HEADER, [camt_row("02.01.25", "-1,00")]))
        tx = self.db.query_one("SELECT id FROM bank_transaction")[0]
        cat = self.db.execute("INSERT INTO category (name, kind) VALUES ('Test', 'expense')").lastrowid
        rule = self.db.execute("INSERT INTO category_rule (category_id, name, purpose_pattern) VALUES (?, 'r', 'x')", (cat,)).lastrowid
        self.db.execute("INSERT INTO transaction_category (transaction_id, category_id, rule_id, assigned_by) VALUES (?, ?, ?, 'rule')", (tx, cat, rule))
        self.db.execute("INSERT INTO transaction_category (transaction_id, category_id, assigned_by) VALUES (?, ?, 'manual')", (tx, cat))
        self.db.execute("INSERT INTO contract_transaction (akte_key, transaction_id, linked_by, rejected) VALUES ('a/b', ?, 'auto', 1)", (tx,))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by, rejected) "
                            "VALUES ('p', ?, ?, 'manual', 1)", ("a" * 64, tx))
        with self.db.transaction():
            self.db.execute("DELETE FROM transaction_source")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("DELETE FROM bank_transaction WHERE id = ?", (tx,))


class MatcherTest(ImportCase):
    def booking(self, line, purpose, text="KARTENZAHLUNG"):
        import datetime
        return ParsedBooking(line=line, booking_date=datetime.date(2025, 1, 5), amount_cents=-500, raw="r",
                             booking_text=text, purpose=purpose)

    def test_same_text_first_then_most_similar_then_new(self):
        existing = [{"id": 1, "booking_text": "KARTENZAHLUNG", "purpose": "Tankstelle Nord", "counterparty_name": None, "counterparty_iban": None},
                    {"id": 2, "booking_text": "KARTENZAHLUNG", "purpose": "Baeckerei", "counterparty_name": None, "counterparty_iban": None}]
        incoming = [self.booking(1, "Bäckerei Süd"), self.booking(2, "Tankstelle Nord"), self.booking(3, "Kiosk")]
        matches = BookingMatcher().match(existing, incoming)
        self.assertEqual([(m.incoming.line, m.existing and m.existing["id"], m.kind) for m in matches],
                         [(1, 2, "same_amount"), (2, 1, "same_text"), (3, None, "new")])

    def test_dedup_key(self):
        key = DedupKey.make("2025-01-05", -500, 3)
        self.assertEqual((key, DedupKey.slot(key)), ("v1:2025-01-05:-500:3", 3))
        with self.assertRaises(ValueError):
            DedupKey.slot("v2:2025-01-05:-500:3")
