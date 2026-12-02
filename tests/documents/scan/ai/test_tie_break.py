"""The tie-break ('Drittlesung') of disputed numbers with a fake client and renderer over invented page records:
settled values change the transcript of record and clear the doubt, 'unleserlich' keeps the page flagged with
both alternatives, a rerun makes no call, an old cache entry without a tie-break still loads unchanged, a page
whose readings agree (or a run without --gruendlich) gets no call, the grouping keeps seeing the raw reading.
Invented data only."""
from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

from documents.scan.ai.fake_scan_client import FakeScanClient
from documents.scan.ai.test_reading_run import ReadingRunCase
from papierkram.documents.scan.ai.number_disputes import NumberDisputes
from papierkram.documents.scan.ai.page_verdict import PageVerdict
from papierkram.documents.scan.ai.reading_estimate import ReadingEstimate
from papierkram.documents.scan.ai.tie_break_prompt import TieBreakPrompt
from papierkram.documents.scan.grouping.page_view import PageView
from papierkram.documents.scan.page_record import PageRecord

FIRST = "Rechnung vom 30.11.199\nKundennummer 4711 Betrag 12,50 EUR"
SECOND = "Rechnung vom 30.11.1993\nKundennummer 4711 Betrag 12,50 EUR"


def disputed(first: str = FIRST, second: str = SECOND, *tie_breaks) -> dict:
    return {"1.1": [FakeScanClient.page(handschrift=True, transkript=first),
                    FakeScanClient.page(handschrift=True, transkript=second), *tie_breaks]}


class TieBreakTests(ReadingRunCase):
    def tie_break_calls(self, fake):
        return [r for r in fake.requests if r["stage"] == "drittlesen"]

    def test_settled_value_replaces_the_disputed_one_and_clears_the_flag(self):
        feed = self.feed(["inhalt"])
        fake = FakeScanClient(disputed("Rechnung vom 30.11.199\nKundennummer 4711 Betrag 12,50 EUR",
                                       "Rechnung vom 30.11.1993\nKundennummer 4717 Betrag 12,50 EUR",
                                       FakeScanClient.tie_break((1, "gelesen", "30.11.1993"),
                                                                (2, "gelesen", "4711"))))
        report = self.run_reading(fake, thorough=True)
        calls = self.tie_break_calls(fake)
        self.assertEqual(1, len(calls))
        call = calls[0]
        self.assertEqual(("claude-opus-5-5", "max"), (call["model"], call["effort"]))
        self.assertEqual(2, len([b for b in call["params"]["messages"][0]["content"] if b["type"] == "image"]))
        self.assertIn("30.11.199“", call["text"])
        self.assertIn("4717", call["text"])
        bands = [c for c in self.renderer.calls if len(c) == 6]
        self.assertEqual([TieBreakPrompt.BAND_EDGE] * 2, [c[2] for c in bands])
        record = self.record(feed, 1)
        self.assertEqual("Rechnung vom 30.11.1993\nKundennummer 4711 Betrag 12,50 EUR",
                         PageVerdict.reading(record).text)
        self.assertEqual("", PageVerdict.doubt(record))
        self.assertTrue(PageVerdict.settled(record))
        self.assertEqual("per Drittlesung geklärt", PageVerdict.note(record))
        self.assertEqual(1, report.counts["drittgelesen"])
        self.assertEqual([("1.1", "per Drittlesung geklärt")], report.tie_breaks)
        self.assertIn("drittlesen", {e["stufe"] for e in self.store.ledger.entries()})
        self.assertTrue(PageVerdict.raw_reading(record).text.startswith("Rechnung vom 30.11.199\n"))

    def test_third_value_and_value_only_the_verification_has(self):
        feed = self.feed(["inhalt"])
        fake = FakeScanClient(disputed("Datum 30.11.199 Betrag EUR", "Datum 30.11.1993 Betrag 12,50 EUR",
                                       FakeScanClient.tie_break((1, "gelesen", "30.11.1998"),
                                                                (2, "gelesen", "12,50"))))
        self.run_reading(fake, thorough=True)
        record = self.record(feed, 1)
        self.assertEqual("Datum 30.11.1998 Betrag 12,50 EUR", PageVerdict.reading(record).text)
        self.assertTrue(PageVerdict.settled(record))

    def test_not_legible_keeps_the_flag_with_both_alternatives(self):
        feed = self.feed(["inhalt"])
        fake = FakeScanClient(disputed(FIRST, SECOND, FakeScanClient.tie_break((1, "unleserlich", ""))))
        report = self.run_reading(fake, thorough=True)
        record = self.record(feed, 1)
        doubt = PageVerdict.doubt(record)
        self.assertIn("Drittlesung offen", doubt)
        self.assertIn("Lesung '30.11.199', Prüflesung '30.11.1993'", doubt)
        self.assertNotIn("Zahlen weichen ab", doubt)
        self.assertFalse(PageVerdict.settled(record))
        self.assertEqual(FIRST, PageVerdict.reading(record).text)
        self.assertIn("Drittlesung offen", report.tie_breaks[0][1])

    def test_rerun_makes_no_call(self):
        self.feed(["inhalt"])
        self.run_reading(FakeScanClient(disputed(FIRST, SECOND, FakeScanClient.tie_break((1, "unleserlich", "")))),
                         thorough=True)
        again = FakeScanClient()
        report = self.run_reading(again, thorough=True)
        self.assertEqual([], again.requests)
        self.assertEqual(1, report.counts["fertig"])

    def test_page_without_deviation_gets_no_call(self):
        self.feed(["inhalt"])
        fake = FakeScanClient(disputed(SECOND, SECOND))
        self.run_reading(fake, thorough=True)
        self.assertEqual(["lesen", "klaeren"], [r["stage"] for r in fake.requests])

    def test_only_with_thorough(self):
        feed = self.feed(["inhalt"])
        fake = FakeScanClient(disputed())
        self.run_reading(fake)
        self.assertEqual([], self.tie_break_calls(fake))
        self.assertIn("Zahlen weichen ab", PageVerdict.doubt(self.record(feed, 1)))

    def test_old_cache_entry_without_tie_break_loads_unchanged(self):
        feed = self.feed(["inhalt"])
        self.run_reading(FakeScanClient(disputed()))
        old = self.record(feed, 1).to_dict()
        self.assertNotIn("drittlesungen", old)
        loaded = PageRecord.from_dict(old)
        self.assertEqual((), loaded.tie_breaks)
        self.assertEqual(old, loaded.to_dict())
        self.assertIn("Zahlen weichen ab", PageVerdict.doubt(loaded))
        self.run_reading(FakeScanClient({"1.1": FakeScanClient.tie_break((1, "gelesen", "30.11.1993"))}),
                         thorough=True)
        new = self.record(feed, 1).to_dict()
        self.assertEqual(1, len(new["drittlesungen"]))
        self.assertEqual(new, PageRecord.from_dict(new).to_dict())
        self.assertEqual({k: v for k, v in new.items() if k != "drittlesungen"}, old)

    def test_new_reading_makes_the_tie_break_stale(self):
        feed = self.feed(["inhalt"])
        self.run_reading(FakeScanClient(disputed(FIRST, SECOND, FakeScanClient.tie_break((1, "gelesen", "30.11.1993")))),
                         thorough=True)
        record = self.record(feed, 1)
        self.assertIsNotNone(PageVerdict.tie_break(record))
        other = PageVerdict.verification(record)
        from dataclasses import replace
        changed = record.with_reading(replace(other, answer={**other.answer, "transkript": SECOND + " 99"}))
        self.assertIsNone(PageVerdict.tie_break(changed))

    def test_grouping_sees_the_raw_reading(self):
        feed = self.feed(["inhalt"])
        self.run_reading(FakeScanClient(disputed(FIRST, SECOND, FakeScanClient.tie_break((1, "gelesen", "30.11.1993")))),
                         thorough=True)
        record = self.record(feed, 1)
        place = SimpleNamespace(record=record, feed=SimpleNamespace(nr=1, blocked=""), number=1, ref="1.1")
        self.assertEqual(FIRST, PageView.of(place, 0).answer["transkript"])

    def test_status_counts_tie_breaks(self):
        from papierkram.documents.scan.scan_status import ScanStatus
        self.feed(["inhalt"])
        self.run_reading(FakeScanClient(disputed()))
        self.assertEqual({"ausstehend": 1}, ScanStatus(self.store).to_dict()["drittlesung"])
        self.run_reading(FakeScanClient({"1.1": FakeScanClient.tie_break((1, "gelesen", "30.11.1993"))}),
                         thorough=True)
        status = ScanStatus(self.store)
        self.assertEqual({"geklaert": 1}, status.to_dict()["drittlesung"])
        self.assertTrue(any("per Drittlesung geklärt 1" in line for line in status.lines()))

    def test_estimate_counts_a_pending_tie_break(self):
        feed = self.feed(["inhalt"])
        self.run_reading(FakeScanClient(disputed()))
        record = self.record(feed, 1)
        estimate = ReadingEstimate(self.settings, thorough=True).of([(record.local, record)])
        self.assertEqual(1, estimate.counts["drittlesen"])
        self.assertGreater(estimate.usd, Decimal("0.05"))
        self.assertIn("Drittlesungen", estimate.text())
        self.assertEqual(Decimal(0), ReadingEstimate(self.settings).of([(record.local, record)]).usd)

    def test_disputes_pair_neighbours_and_ignore_moved_numbers(self):
        disputes = NumberDisputes.of("A 1 B 22 C 333", "A 1 B 23 C 333")
        self.assertEqual([("22", "23")], [(d.first, d.second) for d in disputes])
        self.assertEqual([], NumberDisputes.of("A 1 B 2", "B 2 A 1"))
        alone = NumberDisputes.of("Nr 5", "Nr 5 und 6")
        self.assertEqual([(None, "6")], [(d.first, d.second) for d in alone])


if __name__ == "__main__":
    import unittest
    unittest.main()
