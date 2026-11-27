import json
import unittest

from banking.bank_files import CAMT_HEADER, GIRO, LEGACY_HEADER, LOAN, camt_row, quoted, write_sparkasse
from banking.fake_statement_importer import write_statement
from banking.import_case import ImportCase
from finanzanalyse.banking.gap_finder import GapFinder
from finanzanalyse.banking.reconciler import Reconciler
from finanzanalyse.banking.status_service import StatusService
from support.cli_case import CliCase


def bal(day, cents):
    return {"balance_date": day, "balance_cents": cents}


def daily(date, total, n=1):
    return {"booking_date": date, "total": total, "n": n}


def file(start, end, content_filter="none"):
    return {"period_start": start, "period_end": end, "content_filter": content_filter}


class ReconcilerTest(unittest.TestCase):
    def setUp(self):
        self.reconciler = Reconciler()

    def test_matching_sections_are_ok(self):
        r = self.reconciler.reconcile([bal("2025-01-31", 1000), bal("2025-02-28", 1500)],
                                      [daily("2025-01-31", -50), daily("2025-02-10", 300, 2), daily("2025-02-28", 200)])
        self.assertTrue(r.ok)
        self.assertEqual(len(r.steps), 1)
        step = r.steps[0]
        self.assertEqual((step.booked, step.bookings, step.expected, step.difference), (500, 3, 500, 0))

    def test_deviation_reports_the_difference(self):
        r = self.reconciler.reconcile([bal("2025-01-31", 1000), bal("2025-02-28", 1500)], [daily("2025-02-10", 450)])
        self.assertFalse(r.ok)
        self.assertEqual([(s.expected, s.booked, s.difference) for s in r.failed], [(500, 450, -50)])
        self.assertEqual(r.to_dict()["steps"][0]["difference"], -50)

    def test_conflicting_balances_on_one_day(self):
        r = self.reconciler.reconcile([bal("2025-01-31", 1000), bal("2025-01-31", 900)], [daily("2025-01-15", 10)])
        self.assertFalse(r.ok)
        self.assertEqual(r.conflicts, [{"date": "2025-01-31", "balances": [900, 1000]}])
        self.assertEqual(r.steps, [])

    def test_identical_balances_on_one_day_are_no_conflict(self):
        r = self.reconciler.reconcile([bal("2025-01-31", 1000), bal("2025-01-31", 1000)], [])
        self.assertTrue(r.ok)
        self.assertEqual(r.checkpoints, 2)

    def test_implied_opening_balance(self):
        r = self.reconciler.reconcile([bal("2025-01-31", 1000)], [daily("2025-01-05", -200), daily("2025-01-20", 50, 2)])
        self.assertEqual((r.opening_date, r.opening_balance), ("2025-01-05", 1150))
        self.assertEqual(r.steps, [])
        self.assertEqual(r.unchecked_bookings, 0)

    def test_no_opening_balance_without_bookings_before_first_balance(self):
        r = self.reconciler.reconcile([bal("2025-01-01", 1000)], [daily("2025-02-01", 5)])
        self.assertIsNone(r.opening_balance)

    def test_unchecked_bookings_after_last_balance(self):
        r = self.reconciler.reconcile([bal("2025-01-31", 1000)], [daily("2025-01-31", 1), daily("2025-02-03", 5),
                                                                  daily("2025-02-09", 6, 2)])
        self.assertEqual((r.unchecked_bookings, r.unchecked_after), (3, "2025-01-31"))

    def test_no_balances(self):
        r = self.reconciler.reconcile([], [daily("2025-01-31", 1)])
        self.assertEqual((r.checkpoints, r.steps, r.opening_balance, r.unchecked_bookings), (0, [], None, 0))


class GapFinderTest(unittest.TestCase):
    def test_months_without_bookings(self):
        self.assertEqual(GapFinder.months_without_bookings(["2024-11-05", "2025-02-01", "2025-02-20", "2025-04-30"]),
                         ["2024-12", "2025-01", "2025-03"])
        self.assertEqual(GapFinder.months_without_bookings([]), [])
        self.assertEqual(GapFinder.months_without_bookings(["2025-03-01"]), [])

    def test_coverage_complete_merges_adjacent_and_overlapping_files(self):
        c = GapFinder.coverage([file("2025-01-01", "2025-01-31"), file("2025-02-01", "2025-02-28"),
                                file("2025-02-15", "2025-03-10")])
        self.assertEqual(c, {"complete": [("2025-01-01", "2025-03-10")], "filtered_only": [], "uncovered": []})

    def test_coverage_uncovered_hole_between_complete_periods(self):
        c = GapFinder.coverage([file("2025-01-01", "2025-01-31"), file("2025-03-01", "2025-03-31")])
        self.assertEqual(c["uncovered"], [("2025-02-01", "2025-02-28")])

    def test_coverage_filtered_only(self):
        c = GapFinder.coverage([file("2024-01-01", "2024-12-31", "debits_only"), file("2024-07-01", "2025-06-30")])
        self.assertEqual(c["filtered_only"], [("2024-01-01", "2024-06-30")])
        self.assertEqual(c["complete"], [("2024-07-01", "2025-06-30")])
        self.assertEqual(c["uncovered"], [])

    def test_coverage_filtered_inside_complete_adds_nothing(self):
        c = GapFinder.coverage([file("2024-01-01", "2024-12-31"), file("2024-03-01", "2024-04-30", "credits_only")])
        self.assertEqual(c["filtered_only"], [])

    def test_coverage_filtered_split_by_complete_period(self):
        c = GapFinder.coverage([file("2024-01-01", "2024-12-31", "debits_only"), file("2024-04-01", "2024-06-30")])
        self.assertEqual(c["filtered_only"], [("2024-01-01", "2024-03-31"), ("2024-07-01", "2024-12-31")])

    def test_coverage_ignores_files_without_period(self):
        self.assertEqual(GapFinder.coverage([file(None, None)]),
                         {"complete": [], "filtered_only": [], "uncovered": []})

    def test_missing_statements_within_a_year(self):
        self.assertEqual(GapFinder.missing_statements([(2025, 1), (2025, 4), (2025, 5)]), ["2/2025", "3/2025"])

    def test_missing_statements_year_boundary(self):
        self.assertEqual(GapFinder.missing_statements([(2024, 11), (2025, 1)]), ["12/2024"])
        self.assertEqual(GapFinder.missing_statements([(2024, 12), (2025, 1)]), [])
        self.assertEqual(GapFinder.missing_statements([(2024, 13), (2025, 1)]), [])
        self.assertEqual(GapFinder.missing_statements([(2023, 12), (2025, 1)]), ["1-12/2024"])
        self.assertEqual(GapFinder.missing_statements([(2024, 12), (2025, 3)]), ["1/2025", "2/2025"])

    def test_missing_statements_none(self):
        self.assertEqual(GapFinder.missing_statements([]), [])
        self.assertEqual(GapFinder.missing_statements([(2025, 3), (2025, 3)]), [])


class StatusServiceTest(ImportCase):
    LOAN_PURPOSE = "ReNr. 1 Darl.-Leistung 990011 Fuer 01.10.2026 - 30.10.2026 "

    def loan_file(self, rows):
        return write_sparkasse(self.files / "darlehen.CSV", CAMT_HEADER, rows)

    def loan_row(self, day, saldo=None):
        purpose = self.LOAN_PURPOSE + (f"Saldo: {saldo} " if saldo else "Tilgung 1.000,00 ")
        return camt_row(day, "1000,00", text="GUTSCHRIFT", purpose=purpose, account=LOAN, iban=GIRO)

    def only(self):
        statuses = StatusService(self.db).accounts()
        self.assertEqual(len(statuses), 1)
        return statuses[0]

    def test_loan_with_saldo_texts_reconciles(self):
        self.service.import_file(self.loan_file([
            self.loan_row("31.08.26", "11.000,00-"), self.loan_row("30.09.26", "10.000,00-"),
            self.loan_row("30.10.26", "9.000,00-"), self.loan_row("30.11.26")]))
        s = self.only()
        r = s.reconciliation
        self.assertEqual((s.bookings, s.first_booking, s.last_booking), (4, "2026-08-31", "2026-11-30"))
        self.assertTrue(r.ok)
        self.assertEqual((r.checkpoints, len(r.steps)), (3, 2))
        self.assertEqual((r.opening_date, r.opening_balance), ("2026-08-31", -1200000))
        self.assertEqual((r.unchecked_bookings, r.unchecked_after), (1, "2026-10-30"))
        self.assertTrue(any("Saldenabgleich: OK" in line for line in s.lines()))

    def test_loan_with_wrong_saldo_deviates(self):
        self.service.import_file(self.loan_file([self.loan_row("30.09.26", "10.000,00-"),
                                                 self.loan_row("30.10.26", "8.500,00-")]))
        s = self.only()
        self.assertFalse(s.reconciliation.ok)
        self.assertEqual([x.difference for x in s.reconciliation.failed], [-50000])
        self.assertTrue(any("ABWEICHUNG in 1 von 1" in line for line in s.lines()))

    def test_fake_statements_give_statement_gap(self):
        for number, opening, closing, booked, amount in (
                (1, ("31.12.2024", "100,00"), ("31.01.2025", "88,00"), "10.01.2025", "-12,00"),
                (3, ("28.02.2025", "88,00"), ("31.03.2025", "80,00"), "10.03.2025", "-8,00")):
            self.service.import_file(write_statement(
                self.files / f"auszug{number}.txt", GIRO, 2025, number, opening, closing,
                [("1", booked, amount, "Entgelt", "Gebuehr", "")]))
        s = self.only()
        self.assertEqual(s.missing_statements, ["2/2025"])
        self.assertEqual(s.months_without_bookings, ["2025-02"])
        self.assertTrue(s.reconciliation.ok)
        self.assertEqual(s.reconciliation.checkpoints, 4)
        self.assertEqual(s.files, 2)
        self.assertTrue(any("fehlende Kontoauszüge: 2/2025" in line for line in s.lines()))
        json.dumps(s.to_dict())


class ImportCliTest(CliCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.finanz("init")[0], 0)
        self.src = self.tmp / "quelle"
        self.src.mkdir()
        self.good = write_sparkasse(self.src / "umsatz.CSV", CAMT_HEADER,
                                    [camt_row("02.01.25", "-1,00"), camt_row("03.01.25", "-2,00")])
        self.legacy = self.src / "alt.CSV"
        self.legacy.write_bytes((quoted(LEGACY_HEADER.split(";")) + "\n").encode("cp1252"))

    def test_import_ok_and_rejected_exit_codes(self):
        code, out, err = self.finanz("import", str(self.good))
        self.assertEqual(code, 0, err)
        self.assertIn("2 neu", out)
        code, out, err = self.finanz("import", str(self.good), str(self.legacy))
        self.assertEqual(code, 1)
        self.assertIn("abgelehnt", out + err)

    def test_import_json_parses(self):
        code, out, err = self.finanz("import", "--json", str(self.good), str(self.legacy))
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual([d["status"] for d in data], ["importiert", "abgelehnt"])
        self.assertEqual(data[0]["new"], 2)
        self.assertTrue(data[1]["reason"])

    def test_import_needs_files_or_inbox(self):
        self.assertNotEqual(self.finanz("import")[0], 0)
        self.assertNotEqual(self.finanz("import", "--inbox", str(self.good))[0], 0)

    def test_inbox_removes_imported_and_keeps_rejected(self):
        inbox = self.data / "inbox"
        (inbox / "umsatz.CSV").write_bytes(self.good.read_bytes())
        (inbox / "alt.CSV").write_bytes(self.legacy.read_bytes())
        code, out, err = self.finanz("import", "--inbox")
        self.assertEqual(code, 1)
        self.assertEqual(sorted(p.name for p in inbox.iterdir()), ["alt.CSV"])
        self.assertTrue(self.good.exists(), "files given by path are never removed")
        code, out, err = self.finanz("import", "--inbox", "--json")
        self.assertEqual(code, 1)
        self.assertEqual([d["status"] for d in json.loads(out)], ["abgelehnt"])

    def test_empty_inbox_is_ok(self):
        code, out, err = self.finanz("import", "--inbox")
        self.assertEqual(code, 0)
        self.assertIn("leer", out + err)

    def test_status_text_and_json(self):
        code, out, err = self.finanz("status")
        self.assertEqual(code, 0)
        self.assertIn("noch keine Konten", out + err)
        self.finanz("import", str(self.good))
        (self.data / "inbox" / "wartet.CSV").write_bytes(self.legacy.read_bytes())
        code, out, err = self.finanz("status")
        self.assertEqual(code, 0)
        self.assertIn("Buchungen: 2", out)
        self.assertIn("wartet.CSV", out + err)
        code, out, err = self.finanz("status", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["inbox"], ["wartet.CSV"])
        self.assertEqual(len(data["accounts"]), 1)
        account = data["accounts"][0]
        self.assertEqual((account["bookings"], account["iban"]), (2, GIRO))
        self.assertIn("steps", account["reconciliation"])


if __name__ == "__main__":
    unittest.main()
