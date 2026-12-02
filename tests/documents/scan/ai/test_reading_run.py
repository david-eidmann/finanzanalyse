"""ReadingRun with a fake client and a fake renderer over a store of invented page records: the policy table,
cache/resume, budget stop, paid failure remembered, blocked pages never requested, second reading, the
request shape per model. Invented data only."""
from __future__ import annotations

import hashlib
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

from documents.scan.ai.fake_scan_client import FakeScanClient
from papierkram.documents.scan.ai.page_check import PageCheck
from papierkram.documents.scan.ai.page_failure import PageFailure
from papierkram.documents.scan.ai.page_prompt import PagePrompt
from papierkram.documents.scan.ai.page_reading import PageReading
from papierkram.documents.scan.ai.page_verdict import PageVerdict
from papierkram.documents.scan.ai.reading_estimate import ReadingEstimate
from papierkram.documents.scan.ai.reading_run import ReadingRun
from papierkram.documents.scan.ai.scan_client_factory import ScanClientFactory
from papierkram.documents.scan.ai.scan_model_client import ScanModelClient
from papierkram.documents.scan.feed_record import FeedRecord
from papierkram.documents.scan.local.local_findings import LocalFindings
from papierkram.documents.scan.page_record import PageRecord
from papierkram.documents.scan.scan_settings import ScanSettings
from papierkram.documents.scan.scan_store import ScanStore
from papierkram.documents.transcription.errors import (ApiAuthenticationError, ApiCallError,
                                                       InvalidTranscriptionResponseError)
from support.scratch_dirs import TempDirTestCase


class FakeRenderer:
    def __init__(self):
        self.calls = []

    def jpeg(self, pdf_path, page_no, long_edge, rotation=0, quality=85):
        self.calls.append((Path(pdf_path).name, page_no, long_edge, rotation))
        return f"{Path(pdf_path).name}:{page_no}:{long_edge}:{rotation}".encode()

    def jpeg_band(self, pdf_path, page_no, long_edge, rotation, top, bottom, quality=90):
        self.calls.append((Path(pdf_path).name, page_no, long_edge, rotation, top, bottom))
        return f"{Path(pdf_path).name}:{page_no}:{long_edge}:{rotation}:{top}-{bottom}".encode()

    def close(self):
        pass


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class ReadingRunCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.store = ScanStore(self.tmp)
        self.settings = ScanSettings()
        self.renderer = FakeRenderer()
        self.feeds = 0

    def feed(self, kinds: list[str], blocked: str = "", rotation_sure: bool = True, written: bool = True) -> FeedRecord:
        self.feeds += 1
        nr = self.feeds
        feed_sha = sha(f"feed{nr}")
        hashes = []
        for n, kind in enumerate(kinds, 1):
            page_hash = sha(f"feed{nr}page{n}")
            hashes.append(page_hash)
            local = LocalFindings(595.0, 842.0, (100, 141), kind, written=written and kind == "trenner",
                                  rotation=180, rotation_source="ocr" if rotation_sure else "", rotation_sure=rotation_sure)
            self.store.save_page(PageRecord(page_hash, ((feed_sha, n),), local))
        feed = FeedRecord(nr, feed_sha, f"Scan{nr}.pdf", f"Scan{nr}.pdf", f"2026-12-02T10:00:0{nr}", "2026-12-02",
                          "2026-12-02", blocked, tuple(hashes))
        self.store.save_feed(feed)
        return feed

    def run_reading(self, client, budget=Decimal(10), thorough=False, **kw):
        return ReadingRun(None, self.store, self.settings, budget, 2, thorough, None, client=client,
                          renderer_factory=lambda: self.renderer, **kw).run()

    def record(self, feed: FeedRecord, n: int) -> PageRecord:
        return self.store.page(feed.pages[n - 1])


class PolicyTests(ReadingRunCase):
    def test_policy_table(self):
        feed = self.feed(["leer_sicher", "leer_unsicher", "sichtschutz", "inhalt", "trenner", "leer_unsicher"])
        fake = FakeScanClient({"1.2": FakeScanClient.check("leer"), "1.3": FakeScanClient.check("sichtschutz"),
                               "1.6": [FakeScanClient.check("inhalt"), FakeScanClient.page()],
                               "1.5": [FakeScanClient.page(art="trenner", kuerzel="V1", handschrift=True),
                                       FakeScanClient.page(art="trenner", kuerzel="V1", handschrift=True)]})
        report = self.run_reading(fake)
        calls = {(r["ref"], r["stage"], r["model"]) for r in fake.requests}
        haiku, opus = "claude-haiku-5-5", "claude-opus-5-5"
        self.assertEqual({("1.2", "pruefen", haiku), ("1.3", "pruefen", haiku), ("1.6", "pruefen", haiku),
                          ("1.6", "lesen", opus), ("1.4", "lesen", opus), ("1.5", "lesen", opus),
                          ("1.5", "klaeren", opus)}, calls)
        self.assertFalse(any("fable" in r["model"] for r in fake.requests))
        self.assertEqual([], fake.calls_for("1.1"))
        self.assertEqual("leer", self.record(feed, 2).kind)
        self.assertEqual("inhalt", self.record(feed, 6).kind)
        self.assertEqual(["lesen", "klaeren"], [r.role for r in self.record(feed, 5).readings])
        self.assertEqual(1, report.counts["leer_sicher"])
        self.assertEqual(2, report.counts["geprueft_leer"])
        self.assertEqual(7, len(self.store.ledger.entries()))
        self.assertGreater(report.usd, 0)
        self.assertIsNone(report.stopped)

    def test_thorough_reads_empty_pages_and_disagreement_is_never_empty(self):
        feed = self.feed(["leer_unsicher", "leer_sicher", "leer_unsicher", "leer_unsicher"])
        fake = FakeScanClient({"1.1": [FakeScanClient.check("inhalt"), FakeScanClient.page(art="leer"),
                                       FakeScanClient.page(art="leer")],
                               "1.3": [FakeScanClient.check("inhalt"), FakeScanClient.page(art="inhalt", handschrift=True),
                                       FakeScanClient.page(art="leer")],
                               "1.4": [FakeScanClient.check("leer"), FakeScanClient.page(art="inhalt", lesbarkeit="mittel"),
                                       FakeScanClient.page(art="sichtschutz")]})
        self.run_reading(fake, thorough=True)
        self.assertEqual(3, len(fake.calls_for("1.1")))       # check, reader, second reading (disagreement)
        self.assertEqual("leer", PageVerdict.kind(self.record(feed, 1)))     # both strong readers overrule the check
        for n in (3, 4):        # the reader saw content: it stays content, flagged for Gunnar
            self.assertEqual("inhalt", PageVerdict.kind(self.record(feed, n)))
            self.assertIn("Art", PageVerdict.doubt(self.record(feed, n)))
        self.assertEqual([], fake.calls_for("1.2"))

    def test_check_content_without_second_reading_is_unclear(self):
        feed = self.feed(["leer_unsicher"])
        check = PageCheck("claude-haiku-5-5", 1, "inhalt", "Zeilen", {}, "0.0003", "2026-12-02")
        reading = PageReading("claude-opus-5-5", PagePrompt.VERSION, 2200, 0, {}, "0.03", "2026-12-02",
                              FakeScanClient.page(art="leer"))
        record = self.record(feed, 1).with_check(check).with_reading(reading)
        self.assertEqual("unklar", PageVerdict.kind(record))      # no verification yet
        self.assertIn("Prüfung sah Inhalt", PageVerdict.doubt(record))

    def test_thorough_reads_a_page_the_check_calls_empty(self):
        self.feed(["sichtschutz"])
        fake = FakeScanClient({"1.1": [FakeScanClient.check("sichtschutz"), FakeScanClient.page(art="sichtschutz")]})
        self.run_reading(fake, thorough=True)
        self.assertEqual(["claude-haiku-5-5", "claude-opus-5-5"], [r["model"] for r in fake.calls_for("1.1")])

    def test_blocked_feed_never_requested(self):
        self.feed(["inhalt", "leer_unsicher"], blocked="privat")
        self.feed(["inhalt"])
        fake = FakeScanClient()
        report = self.run_reading(fake)
        self.assertEqual(["2.1"], [r["ref"] for r in fake.requests])
        self.assertEqual(2, report.counts["gesperrt"])

    def test_page_also_in_a_blocked_feed_is_never_sent(self):
        open_feed = self.feed(["inhalt"])
        blocked_sha = sha("blocked")
        record = self.store.page(open_feed.pages[0]).with_occurrence(blocked_sha, 1)
        self.store.save_page(record)
        self.store.save_feed(FeedRecord(9, blocked_sha, "x.pdf", "x.pdf", "2026-12-02T11:00:00", "", "", "familie",
                                        (record.hash,)))
        fake = FakeScanClient()
        self.run_reading(fake)
        self.assertEqual([], fake.requests)

    def test_second_reading_triggers(self):
        self.feed(["inhalt", "inhalt", "inhalt", "inhalt"])
        fake = FakeScanClient({"1.1": FakeScanClient.page(art="unklar"),
                               "1.2": FakeScanClient.page(lesbarkeit="mittel"),
                               "1.3": FakeScanClient.page(handschrift=True)})
        self.run_reading(fake)
        second = [r for r in fake.requests if r["stage"] == "klaeren"]
        self.assertEqual(["1.1", "1.2", "1.3"], sorted(r["ref"] for r in second))
        self.assertTrue(all(r["effort"] == "xhigh" and r["model"] == "claude-opus-5-5" for r in second))
        self.assertTrue(all("fallbacks" in r["params"] for r in second))

    def test_local_ink_but_reader_empty_gets_a_second_reading(self):
        feed = self.feed(["inhalt"])
        fake = FakeScanClient({"1.1": [FakeScanClient.page(art="leer"), FakeScanClient.page(art="inhalt")]})
        self.run_reading(fake)
        self.assertEqual(["lesen", "klaeren"], [r["stage"] for r in fake.requests])
        record = self.record(feed, 1)
        self.assertEqual("inhalt", PageVerdict.kind(record))
        self.assertEqual("klaeren", PageVerdict.reading(record).role)   # only the verification found content
        self.assertIn("Art", PageVerdict.doubt(record))

    def test_effort_per_mode(self):
        self.feed(["inhalt"])
        fake = FakeScanClient()
        self.run_reading(fake)
        self.feed(["inhalt"])
        self.run_reading(fake, thorough=True)
        self.assertEqual(["medium", "high"], [r["effort"] for r in fake.requests])

    def test_old_second_reading_is_redone_once_first_reading_kept(self):
        feed = self.feed(["inhalt"])
        first = PageReading("claude-opus-5-5", PagePrompt.VERSION, 2200, 180, {}, "0.06", "2026-12-02",
                            FakeScanClient.page(handschrift=True))
        old = PageReading("claude-fable-5-2", PagePrompt.VERSION, 2200, 180, {}, "0.18", "2026-12-02",
                          FakeScanClient.page(handschrift=True), role="klaeren")
        self.store.save_page(self.record(feed, 1).with_reading(first).with_reading(old))
        fake = FakeScanClient()
        self.run_reading(fake)
        self.assertEqual([("klaeren", "claude-opus-5-5")], [(r["stage"], r["model"]) for r in fake.requests])
        self.assertEqual(180, self.renderer.calls[0][3])          # sent as the reader found it upright
        again = FakeScanClient()
        self.run_reading(again)
        self.assertEqual([], again.requests)

    def test_numbers_disagreement_is_doubt_but_content_stays(self):
        feed = self.feed(["inhalt"])
        fake = FakeScanClient({"1.1": [FakeScanClient.page(handschrift=True, transkript="Betrag 12,50 EUR am 7.4.2021"),
                                       FakeScanClient.page(handschrift=True, transkript="Betrag 12,50 EUR am 1.4.2021")]})
        self.run_reading(fake)
        record = self.record(feed, 1)
        self.assertEqual("inhalt", PageVerdict.kind(record))
        self.assertIn("7.4.2021", PageVerdict.doubt(record))
        self.assertEqual("lesen", PageVerdict.reading(record).role)

    def test_agreeing_readings_no_doubt(self):
        feed = self.feed(["inhalt"])
        self.run_reading(FakeScanClient({"1.1": FakeScanClient.page(handschrift=True, transkript="am 30.11.93")}))
        self.assertEqual("", PageVerdict.doubt(self.record(feed, 1)))

    def test_progress_lines(self):
        self.feed(["inhalt", "inhalt"])
        lines = []
        ReadingRun(None, self.store, self.settings, Decimal(10), 1, False, lines.append, client=FakeScanClient(),
                   renderer_factory=lambda: self.renderer).run()
        self.assertRegex(lines[0], r"^\[1/2\] gelesen 1\.\d inhalt 0,\d\d USD \(Summe 0,\d\d USD\)$")
        self.assertTrue(lines[1].startswith("[2/2] gelesen"))

    def test_separator_from_format_sent_upright(self):
        self.feed(["trenner"], rotation_sure=False)
        record = self.store.page(self.store.feeds()[0].pages[0])
        from dataclasses import replace
        self.store.save_page(replace(record, local=replace(record.local, rotation=270, rotation_source="format")))
        self.run_reading(FakeScanClient())
        self.assertEqual(270, self.renderer.calls[0][3])

    def test_disagreement_flags(self):
        feed = self.feed(["trenner"])
        fake = FakeScanClient({"1.1": [FakeScanClient.page(art="trenner", kuerzel="V1", transkript="V1 Ordner"),
                                       FakeScanClient.page(art="trenner", kuerzel="VI", transkript="VI Ordner 2")]})
        report = self.run_reading(fake)
        flags = [f for _, f in report.flags]
        self.assertTrue(any(f.startswith("Kürzel") for f in flags), flags)
        self.assertTrue(any(f.startswith("Zahlen") for f in flags), flags)
        record = self.record(feed, 1)
        self.assertEqual("V1", PageVerdict.reading(record).answer["kuerzel"])    # the first reading stays of record
        self.assertIn("Kürzel", PageVerdict.doubt(record))
        self.assertEqual("trenner", PageVerdict.kind(record))

    def test_image_rotated_upright_only_when_sure(self):
        self.feed(["inhalt"], rotation_sure=True)
        self.feed(["inhalt"], rotation_sure=False)
        self.run_reading(FakeScanClient())
        self.assertEqual([("Scan1.pdf", 1, 2200, 180), ("Scan2.pdf", 1, 2200, 0)], sorted(self.renderer.calls))

    def test_reading_rotation_adds_the_answer(self):
        feed = self.feed(["inhalt"])
        self.run_reading(FakeScanClient({"1.1": FakeScanClient.page(drehung=90)}))
        self.assertEqual(270, self.record(feed, 1).rotation)


class CacheAndBudgetTests(ReadingRunCase):
    def test_second_run_makes_no_call(self):
        self.feed(["inhalt", "leer_unsicher", "trenner"])
        self.run_reading(FakeScanClient())
        again = FakeScanClient()
        report = self.run_reading(again)
        self.assertEqual([], again.requests)
        self.assertEqual(3, report.counts["fertig"])

    def test_other_model_does_not_reread_unless_asked(self):
        self.feed(["inhalt"])
        self.run_reading(FakeScanClient())
        fake = FakeScanClient()
        self.run_reading(fake, model="claude-sonnet-5-5")
        self.assertEqual([], fake.requests)
        self.run_reading(fake, model="claude-sonnet-5-5", reread=True)
        self.assertEqual(["claude-sonnet-5-5"], [r["model"] for r in fake.requests])
        again = FakeScanClient()
        self.run_reading(again, model="claude-sonnet-5-5", reread=True)
        self.assertEqual([], again.requests)

    def test_new_prompt_version_reads_again(self):
        feed = self.feed(["inhalt"])
        old = PageReading("claude-opus-5-5", PagePrompt.VERSION - 1, 2200, 0, {}, "0.05", "2026-12-01",
                          FakeScanClient.page())
        self.store.save_page(self.record(feed, 1).with_reading(old))
        fake = FakeScanClient()
        self.run_reading(fake)
        self.assertEqual(1, len(fake.requests))

    def test_budget_stops_sending(self):
        self.feed(["inhalt"] * 10)
        fake = FakeScanClient()
        report = self.run_reading(fake, budget=Decimal("0.25"))
        self.assertLess(len(fake.requests), 10)
        self.assertGreater(len(fake.requests), 0)
        self.assertIn("Budget", report.stopped)
        self.assertFalse(report.failed)
        self.assertLessEqual(report.usd, Decimal("0.25"))
        self.assertEqual(10 - len(fake.requests), report.counts["offen"])

    def test_paid_failure_remembered_and_given_up(self):
        feed = self.feed(["inhalt"])
        bad = InvalidTranscriptionResponseError("Seite 1.1: passt nicht").with_usage(FakeScanClient.USAGE)
        fake = FakeScanClient({"1.1": [bad, bad, FakeScanClient.page()]})
        report = self.run_reading(fake)
        record = self.record(feed, 1)
        self.assertEqual(2, record.failures_of("lesen", PagePrompt.VERSION))
        self.assertEqual(2, len(fake.requests))       # second round tried once more, then given up
        self.assertEqual(1, report.counts["aufgegeben"])
        self.assertEqual(2, len(self.store.ledger.entries()))
        again = FakeScanClient()
        self.run_reading(again)
        self.assertEqual([], again.requests)

    def test_auth_error_stops_at_once(self):
        self.feed(["inhalt"] * 6)
        fake = FakeScanClient({"1.1": ApiAuthenticationError("Schlüssel abgelehnt", status=401),
                               "1.2": ApiAuthenticationError("Schlüssel abgelehnt", status=401)})
        report = self.run_reading(fake)
        self.assertTrue(report.failed)
        self.assertIn("abgelehnt", report.stopped)
        self.assertLessEqual(len(fake.requests), 3)

    def test_repeated_api_errors_stop(self):
        self.feed(["inhalt"] * 8)
        fake = FakeScanClient({f"1.{n}": ApiCallError("Serverfehler", status=500, retryable=True)
                               for n in range(1, 9)})
        report = self.run_reading(fake)
        self.assertTrue(report.failed)
        self.assertLess(len(fake.requests), 8)
        self.assertEqual(0, len(self.store.ledger.entries()))

    def test_client_made_through_the_factory_only_when_needed(self):
        self.feed(["leer_sicher"])
        with mock.patch.object(ScanClientFactory, "create", side_effect=AssertionError("no client needed")):
            ReadingRun(None, self.store, self.settings, Decimal(1), renderer_factory=lambda: self.renderer).run()
        self.feed(["inhalt"])
        fake = FakeScanClient()
        with mock.patch.object(ScanClientFactory, "create", return_value=fake):
            ReadingRun(None, self.store, self.settings, Decimal(1), renderer_factory=lambda: self.renderer).run()
        self.assertEqual(1, len(fake.requests))

    def test_estimate_of_pages(self):
        pages = [(LocalFindings(1, 1, (1, 1), k), None) for k in ("inhalt", "leer_unsicher", "leer_sicher")]
        estimate = ReadingEstimate(self.settings, thorough=True).of(pages)
        self.assertGreater(estimate.usd, Decimal("0.05"))
        self.assertLess(estimate.usd, Decimal("0.5"))
        self.assertIn("USD", estimate.text())
        done = self.feed(["inhalt"])
        self.run_reading(FakeScanClient())
        record = self.record(done, 1)
        self.assertEqual(Decimal(0), ReadingEstimate(self.settings).of([(record.local, record)]).usd)


class RequestShapeTests(unittest.TestCase):
    def test_haiku_gets_no_refusal_fallback(self):
        params = ScanModelClient.build_params("claude-haiku-5-5", "S", {"type": "object"}, "low", 100, b"x", "t")
        self.assertNotIn("fallbacks", params)
        self.assertNotIn("betas", params)
        self.assertNotIn("thinking", params)

    def test_strong_models_get_fallback_cached_system_image_before_text(self):
        for model in ("claude-opus-5-5", "claude-sonnet-5-5"):
            params = ScanModelClient.build_params(model, "S", {"type": "object"}, "medium", 100, b"x", "t")
            self.assertEqual("default", params["fallbacks"])
            self.assertEqual({"type": "ephemeral"}, params["system"][0]["cache_control"])
            self.assertEqual(["image", "text"], [b["type"] for b in params["messages"][0]["content"]])
            self.assertEqual("json_schema", params["output_config"]["format"]["type"])
            self.assertNotIn("thinking", params)
            self.assertNotIn("tool_choice", params)

    def test_records_round_trip(self):
        check = PageCheck("claude-haiku-5-5", 1, "leer", "nichts", {"input_tokens": 1}, "0.0001", "2026-12-02")
        self.assertEqual(check, PageCheck.from_dict(check.to_dict()))
        failure = PageFailure("lesen", "claude-opus-5-5", 2, "kaputt", {}, "0.01", "2026-12-02")
        self.assertEqual(failure, PageFailure.from_dict(failure.to_dict()))
        with self.assertRaises(ValueError):
            PageCheck.from_dict({**check.to_dict(), "extra": 1})


if __name__ == "__main__":
    unittest.main()
