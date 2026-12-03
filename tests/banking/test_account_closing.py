"""Closing an account ('papierkram konto schliessen|oeffnen'), what 'status' makes of it, the hint for
silent open accounts and the import guard for bookings after the closing day (invented data)."""
import datetime
import json
import unittest

from banking.bank_files import CAMT_HEADER, GIRO, LOAN, camt_row, write_sparkasse
from banking.import_case import ImportCase
from papierkram.analysis.ledger import Ledger
from papierkram.banking.account_closing import AccountClosing
from papierkram.banking.account_closings import AccountClosings
from papierkram.banking.derived_tables import DerivedTables
from papierkram.banking.account_error import AccountError
from papierkram.banking.account_silence import AccountSilence
from papierkram.banking.file_import_result import FileImportResult
from papierkram.banking.status_service import StatusService
from support.cli_case import CliCase

D = datetime.date
TODAY = D(2026, 12, 3)


class AccountSilenceTest(unittest.TestCase):
    def test_limit_is_rhythm_plus_slack(self):
        self.assertEqual(AccountSilence.limit_days("giro"), 31 + AccountSilence.SLACK_DAYS)
        self.assertEqual(AccountSilence.limit_days("loan"), 92 + AccountSilence.SLACK_DAYS)
        self.assertEqual(AccountSilence.limit_days("savings"), 365 + AccountSilence.SLACK_DAYS)
        self.assertEqual(AccountSilence.limit_days("other"), AccountSilence.DEFAULT_RHYTHM_DAYS + AccountSilence.SLACK_DAYS)

    def test_silent_only_beyond_the_limit(self):
        limit = AccountSilence.limit_days("giro")
        at_limit = (TODAY - datetime.timedelta(days=limit)).isoformat()
        beyond = (TODAY - datetime.timedelta(days=limit + 1)).isoformat()
        self.assertIsNone(AccountSilence.silent_since("giro", at_limit, TODAY))
        self.assertEqual(AccountSilence.silent_since("giro", beyond, TODAY), beyond)
        self.assertIsNone(AccountSilence.silent_since("giro", None, TODAY))

    def test_a_loan_may_be_silent_longer_than_a_giro(self):
        day = (TODAY - datetime.timedelta(days=120)).isoformat()
        self.assertEqual(AccountSilence.silent_since("giro", day, TODAY), day)
        self.assertIsNone(AccountSilence.silent_since("loan", day, TODAY))


class AccountClosingTest(ImportCase):
    def setUp(self):
        super().setUp()
        self.giro_file = write_sparkasse(self.files / "giro.CSV", CAMT_HEADER, [
            camt_row("05.01.26", "-1,00"), camt_row("10.03.26", "-2,00"), camt_row("15.06.26", "-3,00")])
        self.service.import_file(self.giro_file)
        self.closing = AccountClosing(self.db, self.data_dir, today=TODAY)

    def status(self, today=TODAY):
        statuses = StatusService(self.db, today=today).accounts()
        self.assertEqual(len(statuses), 1)
        return statuses[0]

    def closed_on(self):
        return self.db.query_one("SELECT closed_on FROM account")["closed_on"]

    def test_close_and_reopen(self):
        change = self.closing.close("4711", D(2026, 6, 30))
        self.assertEqual((change.label, change.closed_on, change.previous),
                         ("Girokonto Sparkasse 4711", "2026-06-30", None))
        self.assertEqual(self.closed_on(), "2026-06-30")
        change = self.closing.close("4711", D(2026, 7, 31))
        self.assertEqual(change.previous, "2026-06-30")
        change = self.closing.reopen("4711")
        self.assertEqual((change.closed_on, change.previous), (None, "2026-07-31"))
        self.assertIsNone(self.closed_on())

    def test_close_on_the_last_booking_day_is_allowed(self):
        self.closing.close("4711", D(2026, 6, 15))
        self.assertEqual(self.closed_on(), "2026-06-15")

    def test_closing_day_lives_in_state_toml_and_survives_a_rebuild(self):
        self.closing.close("4711", D(2026, 6, 30))
        self.assertEqual(AccountClosings.for_data_dir(self.data_dir).all(), {("Sparkasse", "4711"): "2026-06-30"})
        self.reset()                                  # empty database, state.toml stays
        self.service.import_file(self.giro_file)
        self.assertEqual(self.closed_on(), "2026-06-30")
        self.db.execute("UPDATE account SET closed_on = NULL")
        DerivedTables(self.db, self.data_dir).rebuild()
        self.assertEqual(self.closed_on(), "2026-06-30")
        AccountClosing(self.db, self.data_dir, today=TODAY).reopen("4711")
        self.assertEqual(AccountClosings.for_data_dir(self.data_dir).all(), {})
        self.assertIsNone(self.closed_on())

    def test_closing_before_the_last_booking_names_that_day(self):
        with self.assertRaises(AccountError) as caught:
            self.closing.close("4711", D(2026, 6, 14))
        self.assertIn("letzten Buchung am 15.06.2026", str(caught.exception))
        self.assertIsNone(self.closed_on())

    def test_closing_in_the_future_is_refused(self):
        with self.assertRaises(AccountError) as caught:
            self.closing.close("4711", TODAY + datetime.timedelta(days=1))
        self.assertIn("in der Zukunft", str(caught.exception))

    def test_account_by_iban_or_with_leading_zeros(self):
        self.closing.close(GIRO[:4] + " " + GIRO[4:], D(2026, 6, 30))
        self.assertEqual(self.closed_on(), "2026-06-30")
        self.closing.close("0004711", D(2026, 7, 1))
        self.assertEqual(self.closed_on(), "2026-07-01")

    def test_unknown_and_ambiguous_accounts(self):
        with self.assertRaises(AccountError) as caught:
            self.closing.close("999", D(2026, 6, 30))
        self.assertIn("kein Konto '999'", str(caught.exception))
        self.db.execute("INSERT INTO account (bank, account_number, kind, name, storage_key) "
                        "VALUES ('Testbank', '4711', 'giro', 'Konto', 'testbank/4711')")
        with self.assertRaises(AccountError) as caught:
            self.closing.close("4711", D(2026, 6, 30))
        self.assertIn("mehreren Banken (Sparkasse, Testbank)", str(caught.exception))
        self.closing.close("4711", D(2026, 6, 30), bank="testbank")
        self.assertEqual(self.db.query_one("SELECT closed_on FROM account WHERE bank = 'Testbank'")["closed_on"],
                         "2026-06-30")

    def test_depot_is_not_closed_here(self):
        self.db.execute("INSERT INTO account (bank, account_number, kind, name, storage_key) "
                        "VALUES ('Testbank', '555', 'depot', 'Depot', 'testbank/555')")
        with self.assertRaises(AccountError) as caught:
            self.closing.close("555", D(2026, 6, 30))
        self.assertIn("Depot", str(caught.exception))

    def test_parse_day(self):
        self.assertEqual(AccountClosing.parse_day("2026-06-30"), D(2026, 6, 30))
        self.assertEqual(AccountClosing.parse_day("30.06.2026"), D(2026, 6, 30))
        with self.assertRaises(AccountError):
            AccountClosing.parse_day("30.6.")

    # --- status --------------------------------------------------------------------------
    def test_open_account_silent_for_long_gets_the_hint(self):
        s = self.status()
        self.assertEqual((s.closed_on, s.data_until, s.silent_since), (None, "2026-06-15", "2026-06-15"))
        text = "\n".join(s.lines())
        self.assertIn("Hinweis: seit 15.06.2026 keine Datei/Buchung mehr (Grenze für diese Kontoart: 93 Tage)", text)
        self.assertIn("'papierkram konto schliessen 4711 --am JJJJ-MM-TT'", text)
        self.assertFalse(s.has_findings, "a hint, not a finding")

    def test_open_account_with_recent_data_has_no_hint(self):
        s = self.status(today=D(2026, 7, 1))
        self.assertIsNone(s.silent_since)
        self.assertNotIn("Hinweis", "\n".join(s.lines()))

    def test_closed_account_is_not_waited_for_and_names_the_stretch_before_closing(self):
        self.closing.close("4711", D(2026, 6, 30))
        s = self.status()
        self.assertEqual((s.closed_on, s.silent_since, s.missing_before_close), ("2026-06-30", None, ("2026-06-16", "2026-06-30")))
        text = "\n".join(s.lines())
        self.assertIn("Girokonto Sparkasse 4711 (" + GIRO + ") - geschlossen am 30.06.2026", text)
        self.assertIn("Lücke bis zur Schließung: keine Datei reicht über 15.06.2026 hinaus, "
                      "16.06.2026-30.06.2026 fehlt", text)
        self.assertNotIn("keine Datei/Buchung mehr", text)
        self.assertIn("Monate ohne Buchung: 2026-02, 2026-04, 2026-05", text, "gaps inside the lifetime stay")
        data = json.loads(json.dumps(s.to_dict()))
        self.assertEqual((data["closed_on"], data["missing_before_close"]), ("2026-06-30", ["2026-06-16", "2026-06-30"]))

    def test_the_analysis_sees_the_closing_day(self):
        self.closing.close("4711", D(2026, 6, 30))
        coverage, = Ledger(self.db).coverage()
        self.assertEqual(coverage.closed_on, D(2026, 6, 30))

    def test_closed_on_the_last_data_day_has_no_gap_line(self):
        self.closing.close("4711", D(2026, 6, 15))
        s = self.status()
        self.assertIsNone(s.missing_before_close)
        self.assertNotIn("Lücke bis zur Schließung", "\n".join(s.lines()))

    # --- import guard --------------------------------------------------------------------
    def test_bookings_after_the_closing_day_are_refused(self):
        self.closing.close("4711", D(2026, 6, 30))
        later = write_sparkasse(self.files / "spaeter.CSV", CAMT_HEADER, [
            camt_row("20.06.26", "-4,00"), camt_row("02.07.26", "-5,00"), camt_row("09.07.26", "-6,00")])
        before = self.count("bank_transaction")
        preview = self.service.preview(later)
        self.assertEqual(preview.status, FileImportResult.REJECTED)
        result = self.service.try_import(later)
        self.assertEqual(result.status, FileImportResult.REJECTED)
        self.assertIn("seit 30.06.2026 geschlossen, die Datei hat 2 Buchung(en) danach (02.07.2026 bis 09.07.2026)",
                      result.reason)
        self.assertIn("'papierkram konto oeffnen 4711'", result.reason)
        self.assertEqual((self.count("bank_transaction"), self.count("import_file")), (before, 1))
        self.assertEqual(len([p for p in self.data_dir.bank.rglob("*") if p.is_file()]), 1, "no archive copy kept")
        self.closing.reopen("4711")
        self.assertEqual(self.service.try_import(later).status, FileImportResult.IMPORTED)

    def test_older_files_of_a_closed_account_import_as_before(self):
        self.closing.close("4711", D(2026, 6, 30))
        older = write_sparkasse(self.files / "alt.CSV", CAMT_HEADER, [camt_row("05.02.25", "-7,00"),
                                                                      camt_row("30.06.26", "-8,00")])
        self.assertEqual(self.service.try_import(older).status, FileImportResult.IMPORTED)

    def test_other_accounts_are_not_touched_by_the_guard(self):
        self.closing.close("4711", D(2026, 6, 30))
        loan = write_sparkasse(self.files / "darlehen.CSV", CAMT_HEADER, [
            camt_row("30.11.26", "100,00", text="GUTSCHRIFT", purpose="Darl.-Leistung 990011 ", account=LOAN, iban=GIRO)])
        self.assertEqual(self.service.try_import(loan).status, FileImportResult.IMPORTED)


class KontoCliTest(CliCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.cli("init")[0], 0)
        self.src = self.tmp / "quelle"
        self.src.mkdir()
        giro = write_sparkasse(self.src / "umsatz.CSV", CAMT_HEADER,
                               [camt_row("02.01.25", "-1,00"), camt_row("03.02.25", "-2,00")])
        self.assertEqual(self.cli("import", str(giro))[0], 0)

    def test_schliessen_status_oeffnen(self):
        code, out, err = self.cli("konto", "schliessen", "4711", "--am", "28.02.2025")
        self.assertEqual(code, 0, err)
        self.assertIn("Gunnar, Girokonto Sparkasse 4711 gilt als geschlossen am 28.02.2025. "
                      "Zurücknehmen: 'papierkram konto oeffnen 4711'.", out)
        code, out, err = self.cli("status")
        self.assertIn("- geschlossen am 28.02.2025", out)
        self.assertIn("Lücke bis zur Schließung", out)
        self.assertNotIn("kommt seit Längerem nichts mehr", out)
        data = json.loads(self.cli("status", "--json")[1])
        self.assertEqual(data["accounts"][0]["closed_on"], "2025-02-28")
        code, out, err = self.cli("konto", "oeffnen", "4711", "--json")
        self.assertEqual(json.loads(out), {"label": "Girokonto Sparkasse 4711", "closed_on": None,
                                           "previous": "2025-02-28"})
        code, out, err = self.cli("status")
        self.assertIn("Hinweis: seit 03.02.2025 keine Datei/Buchung mehr", out)
        self.assertIn("Bei 1 offenen Konto/Konten kommt seit Längerem nichts mehr", out)
        code, out, err = self.cli("konto", "oeffnen", "4711")
        self.assertIn("war nicht als geschlossen eingetragen", out)

    def test_schliessen_before_last_booking_is_an_error(self):
        code, out, err = self.cli("konto", "schliessen", "4711", "--am", "2025-02-02")
        self.assertEqual(code, 1)
        self.assertIn("letzten Buchung am 03.02.2025", err)


if __name__ == "__main__":
    unittest.main()
