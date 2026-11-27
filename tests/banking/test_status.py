import json
import unittest

from banking.bank_files import (CAMT_HEADER, GIRO, LEGACY_HEADER, LOAN, camt_row, consors_row, quoted, write_consors,
                                write_sparkasse)
from banking.fake_statement_importer import write_statement
from banking.import_case import ImportCase
from banking.pdf.statement_pdf_writer import StatementPdfWriter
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
        self.assertFalse(r.deviates)
        self.assertEqual((r.checkpoints, r.conflicts), (2, []))

    def test_nothing_checked_is_not_ok(self):
        """without two balances no section exists: that is 'unchecked', never 'ok'"""
        for balances in ([], [bal("2025-01-31", 1000)], [bal("2025-01-31", 1000), bal("2025-01-31", 1000)]):
            r = self.reconciler.reconcile(balances, [daily("2025-01-15", -5, 2)])
            self.assertEqual((r.state, r.ok, r.deviates), ("unchecked", False, False), balances)
            self.assertEqual((r.to_dict()["state"], r.to_dict()["ok"]), ("unchecked", False))

    def test_states_ok_and_deviation(self):
        ok = self.reconciler.reconcile([bal("2025-01-31", 1000), bal("2025-02-28", 1500)], [daily("2025-02-10", 500)])
        self.assertEqual((ok.state, ok.ok, ok.deviates), ("ok", True, False))
        bad = self.reconciler.reconcile([bal("2025-01-31", 1000), bal("2025-02-28", 1500)], [daily("2025-02-10", 499)])
        self.assertEqual((bad.state, bad.ok, bad.deviates), ("deviation", False, True))

    def test_how_much_was_checked(self):
        r = self.reconciler.reconcile(
            [bal("2025-01-31", 1000), bal("2025-02-28", 1500)],
            [daily("2025-01-10", 7, 3), daily("2025-01-31", 1), daily("2025-02-10", 500, 2), daily("2025-03-05", 9)])
        self.assertEqual((r.total_bookings, r.checked_bookings), (7, 2))
        self.assertEqual((r.unchecked_before, r.unchecked_until), (4, "2025-01-31"))
        self.assertEqual((r.unchecked_bookings, r.unchecked_after), (1, "2025-02-28"))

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
        self.assertEqual(c, {"complete": [("2025-01-01", "2025-03-10")], "filtered_only": [], "debits_only": [],
                             "credits_only": [], "uncovered": []})

    def test_coverage_uncovered_hole_between_complete_periods(self):
        c = GapFinder.coverage([file("2025-01-01", "2025-01-31"), file("2025-03-01", "2025-03-31")])
        self.assertEqual(c["uncovered"], [("2025-02-01", "2025-02-28")])

    def test_coverage_filtered_only(self):
        c = GapFinder.coverage([file("2024-01-01", "2024-12-31", "debits_only"), file("2024-07-01", "2025-06-30")])
        self.assertEqual(c["filtered_only"], [("2024-01-01", "2024-06-30")])
        self.assertEqual((c["debits_only"], c["credits_only"]), ([("2024-01-01", "2024-06-30")], []))
        self.assertEqual(c["complete"], [("2024-07-01", "2025-06-30")])
        self.assertEqual(c["uncovered"], [])

    def test_coverage_names_the_side_a_filtered_export_holds(self):
        c = GapFinder.coverage([file("2024-01-01", "2024-03-31", "debits_only"),
                                file("2024-03-01", "2024-05-31", "credits_only"), file("2024-05-01", "2024-06-30")])
        self.assertEqual(c["debits_only"], [("2024-01-01", "2024-03-31")])
        self.assertEqual(c["credits_only"], [("2024-03-01", "2024-04-30")])
        self.assertEqual(c["filtered_only"], [("2024-01-01", "2024-04-30")])

    def test_coverage_filtered_inside_complete_adds_nothing(self):
        c = GapFinder.coverage([file("2024-01-01", "2024-12-31"), file("2024-03-01", "2024-04-30", "credits_only")])
        self.assertEqual(c["filtered_only"], [])

    def test_coverage_filtered_split_by_complete_period(self):
        c = GapFinder.coverage([file("2024-01-01", "2024-12-31", "debits_only"), file("2024-04-01", "2024-06-30")])
        self.assertEqual(c["filtered_only"], [("2024-01-01", "2024-03-31"), ("2024-07-01", "2024-12-31")])

    def test_coverage_ignores_files_without_period(self):
        self.assertEqual(GapFinder.coverage([file(None, None)]),
                         {"complete": [], "filtered_only": [], "debits_only": [], "credits_only": [], "uncovered": []})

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
        text = "\n".join(s.lines())
        self.assertIn("Saldenabgleich: OK", text)
        self.assertIn("damit geprüft: 2 von 4 Buchungen", text, "OK says how much it covers")
        self.assertIn("1 Buchungen bis zum ersten bekannten Kontostand (31.08.2026) ungeprüft", text)

    def test_without_balances_the_status_does_not_read_as_ok(self):
        rows = [camt_row(f"{d:02d}.03.24", "-1,00") for d in range(1, 21)]
        self.service.import_file(write_sparkasse(self.files / "nur_soll.CSV", CAMT_HEADER, rows))
        self.service.import_file(write_sparkasse(self.files / "alles.CSV", CAMT_HEADER, [
            camt_row("20.03.24", "-1,00"), camt_row("25.03.24", "50,00"), camt_row("02.04.24", "-3,00")]))
        s = self.only()
        text = "\n".join(s.lines())
        self.assertEqual((s.reconciliation.state, s.reconciliation.ok), ("unchecked", False))
        self.assertIn("Saldenabgleich: NICHT GEPRÜFT", text)
        self.assertNotIn("OK", text)
        self.assertEqual(s.coverage["debits_only"], [("2024-03-01", "2024-03-19")])
        self.assertIn("01.03.2024-19.03.2024 nur aus gefiltertem Export (nur Belastungen) - Gutschriften fehlen", text)
        self.assertIn("Vollständig abgedeckt: 20.03.2024-02.04.2024", text)
        self.assertFalse(s.has_findings)

    def test_credits_only_export_is_named_as_such(self):
        rows = [camt_row(f"{d:02d}.03.24", "1,00") for d in range(1, 21)]
        result = self.service.import_file(write_sparkasse(self.files / "nur_haben.CSV", CAMT_HEADER, rows))
        self.assertIn("nur Gutschriften", result.warnings[0])
        text = "\n".join(self.only().lines())
        self.assertIn("nur aus gefiltertem Export (nur Gutschriften) - Belastungen fehlen", text)
        self.assertNotIn("Vollständig abgedeckt", text)

    def test_opening_balance_is_qualified_when_coverage_has_holes(self):
        for name, start, end, balance in (("a.csv", "02.01.2025", "03.02.2025", "50,00"),
                                          ("b.csv", "03.04.2025", "05.05.2025", "40,00")):
            self.service.import_file(write_consors(self.files / name, [consors_row(end, "-5,00"), consors_row(start, "-5,00")],
                                                   balance=balance, balance_day=end, exported=f"{end}, 08:00:00"))
        text = "\n".join(self.only().lines())
        self.assertIn("Mögliche Lücke: keine Datei hat Buchungen zwischen 04.02.2025-02.04.2025", text)
        self.assertIn("rechnerischer Kontostand vor der ersten Buchung (02.01.2025): 60,00 € - "
                      "nur richtig, wenn in den Lücken oben nichts fehlt", text)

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
        # a bank letter as PDF: text without a statement title
        self.letter = StatementPdfWriter().write(self.src / "Information.pdf", [[(68.0, 100.0, "Neue Preise")]])

    def test_letter_pdf_alone_is_skipped_with_exit_code_0(self):
        code, out, err = self.finanz("import", str(self.letter))
        self.assertEqual(code, 0, err)
        self.assertIn("Information.pdf: übersprungen - keine Bankdatei", out)
        self.assertIn("1 übersprungen", out)
        self.assertNotIn("Information.pdf: abgelehnt", out + err)

    def test_letter_pdf_in_json_has_status_skipped(self):
        code, out, err = self.finanz("import", "--json", str(self.letter))
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual([d["status"] for d in data], ["übersprungen"])
        self.assertIn("kein Kontoauszug", data[0]["reason"])

    def test_inbox_keeps_letter_and_rejected_removes_imported(self):
        inbox = self.data / "inbox"
        (inbox / "umsatz.CSV").write_bytes(self.good.read_bytes())
        (inbox / "Information.pdf").write_bytes(self.letter.read_bytes())
        (inbox / "alt.CSV").write_bytes(self.legacy.read_bytes())
        code, out, err = self.finanz("import", "--inbox", "--json")
        self.assertEqual(code, 1)
        self.assertEqual({d["file_name"]: d["status"] for d in json.loads(out)},
                         {"alt.CSV": "abgelehnt", "Information.pdf": "übersprungen", "umsatz.CSV": "importiert"})
        self.assertEqual(sorted(p.name for p in inbox.iterdir()), ["Information.pdf", "alt.CSV"])
        (inbox / "alt.CSV").unlink()
        code, out, err = self.finanz("import", "--inbox")
        self.assertEqual(code, 0, err)
        self.assertIn("übersprungen", out)
        self.assertEqual([p.name for p in inbox.iterdir()], ["Information.pdf"])

    def test_rejected_line_does_not_repeat_the_file_name(self):
        code, out, err = self.finanz("import", str(self.legacy))
        self.assertEqual(code, 1)
        self.assertNotIn("alt.CSV: abgelehnt - alt.CSV", out + err)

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
        self.assertEqual((account["reconciliation"]["state"], account["reconciliation"]["ok"]), ("unchecked", False),
                         "an account without balances must not read as reconciled")
        self.assertEqual(account["unconfirmed"], [])
        code, out, err = self.finanz("status")
        self.assertIn("Saldenabgleich: NICHT GEPRÜFT", out)
        self.assertIn("Bei 1 Konto/Konten ist kein Saldenabgleich möglich", out)

    def test_status_tells_documents_from_bank_files_in_the_inbox(self):
        """a letter PDF waits for the Akten module, not for 'finanz import --inbox'"""
        inbox = self.data / "inbox"
        (inbox / "Information.pdf").write_bytes(self.letter.read_bytes())
        (inbox / "wartet.CSV").write_bytes(self.legacy.read_bytes())
        code, out, err = self.finanz("status", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual((data["inbox_bank_files"], data["inbox_documents"]), (["wartet.CSV"], ["Information.pdf"]))
        self.assertEqual(sorted(data["inbox"]), ["Information.pdf", "wartet.CSV"])
        code, out, err = self.finanz("status")
        self.assertIn("Im Eingang warten 1 Datei(en): wartet.CSV", out)
        self.assertIn("1 Dokument(e) im Eingang, keine Bankdateien (Information.pdf)", out)
        (inbox / "wartet.CSV").unlink()
        code, out, err = self.finanz("status")
        self.assertNotIn("Im Eingang warten", out)
        self.assertIn("Dokument(e) im Eingang", out)


if __name__ == "__main__":
    unittest.main()
