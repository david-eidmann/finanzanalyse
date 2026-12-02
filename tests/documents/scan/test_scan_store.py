"""ScanStore: ingest copies byte-identically and verifies, is idempotent by sha256, a page in two feeds keeps
one record with two occurrences (and its paid readings), records are read strictly; ScanSettings is strict;
the ledger sums per stage and model. Invented data only."""
import json
from decimal import Decimal
from unittest import mock

from documents.scan.scan_spine_case import FakeAnalyser, ScanSpineCase
from papierkram.core.errors import ConfigError
from papierkram.core.file_hash import FileHash
from papierkram.documents.scan.ai.page_reading import PageReading
from papierkram.documents.scan.scan_error import ScanError
from papierkram.documents.scan.scan_settings import ScanSettings


class IngestTest(ScanSpineCase):
    def test_copy_records_and_idempotence(self):
        src = self.feed(self.tmp / "quelle", "Scan2026-01-05_101500.pdf", pages=3)
        store = self.store()
        analyser = FakeAnalyser()
        feed = store.ingest(src, analyser=analyser)
        self.assertEqual(1, feed.nr)
        self.assertEqual("2026-01-05T10:15:00", feed.scanned)
        self.assertEqual(src.read_bytes(), store.raw_path(feed).read_bytes())
        self.assertEqual(3, len(feed.pages))
        self.assertTrue(all(store.page(h).occurrences == ((feed.sha256, n),) for n, h in enumerate(feed.pages, 1)))
        self.assertTrue(src.exists(), "ingest never touches the source")
        again = self.store().ingest(src, analyser=analyser)
        self.assertEqual(feed, again)
        self.assertEqual(1, len(analyser.calls), "a known feed is not analysed again")
        self.assertEqual(["1.1", "1.2", "1.3"], [p.ref for p in self.store().places()])
        self.assertEqual(feed.pages[1], self.store().place("1.2").record.hash)
        with self.assertRaises(ScanError):
            self.store().place("2.1")

    def test_copy_that_differs_is_removed(self):
        src = self.feed(self.tmp / "quelle", "Scan2026-01-05_101500.pdf")
        store = self.store()
        real = FileHash.sha256
        with mock.patch.object(FileHash, "sha256", side_effect=[real(src), "0" * 64]):
            with self.assertRaises(ScanError):
                store.ingest(src, analyser=FakeAnalyser())
        self.assertEqual([], self.files_below(store.paths.root) if store.paths.root.exists() else [])

    def test_page_in_two_feeds_keeps_its_reading(self):
        a = self.feed(self.tmp / "q", "Scan2026-01-05_101500.pdf", pages=2)
        store = self.store()
        first = store.ingest(a, analyser=FakeAnalyser())
        page = store.page(first.pages[0])
        reading = PageReading("claude-opus-5-5", 1, 2200, 180, {}, "0.05", "2026-01-05", {"art": "inhalt"})
        store.save_page(page.with_reading(reading))
        # a second feed holding the same first page (same image bytes) plus another one
        b = self.tmp / "q" / "Scan2026-01-06_090000.pdf"
        images = [self.scan.text_page(lines=4), self.scan.text_page(lines=20)]
        self.scan.pdf(b, images)
        second = self.store().ingest(b, analyser=FakeAnalyser())
        self.assertEqual(2, second.nr)
        self.assertEqual(first.pages[0], second.pages[0])
        record = self.store().page(first.pages[0])
        self.assertEqual(((first.sha256, 1), (second.sha256, 1)), record.occurrences)
        self.assertEqual((reading,), record.readings)
        self.assertEqual(4, len(self.store().places()))

    def test_same_name_other_bytes_gets_its_own_raw_name(self):
        a = self.feed(self.tmp / "a", "Scan2026-01-05_101500.pdf", seed=0)
        b = self.feed(self.tmp / "b", "Scan2026-01-05_101500.pdf", seed=1)
        store = self.store()
        fa, fb = store.ingest(a, analyser=FakeAnalyser()), store.ingest(b, analyser=FakeAnalyser())
        self.assertNotEqual(fa.file, fb.file)
        self.assertEqual(b.read_bytes(), store.raw_path(fb).read_bytes())

    def test_blocking_only_ever_grows(self):
        src = self.feed(self.tmp / "q", "Scan2026-01-05_101500.pdf")
        store = self.store()
        store.ingest(src, analyser=FakeAnalyser())
        feed = self.store().ingest(src, blocked="liegt in lokal/", analyser=FakeAnalyser())
        self.assertEqual("liegt in lokal/", feed.blocked)
        self.assertEqual("liegt in lokal/", self.store().ingest(src, analyser=FakeAnalyser()).blocked)

    def test_strict_records(self):
        src = self.feed(self.tmp / "q", "Scan2026-01-05_101500.pdf")
        feed = self.store().ingest(src, analyser=FakeAnalyser())
        page_file = self.store().paths.page_file(feed.pages[0])
        data = json.loads(page_file.read_text(encoding="utf-8"))
        data["unbekannt"] = 1
        page_file.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ScanError) as caught:
            self.store().page(feed.pages[0])
        self.assertIn("unbekannt", str(caught.exception))
        self.assertIn(page_file.name, str(caught.exception))


class SettingsAndLedgerTest(ScanSpineCase):
    def test_settings_defaults_and_strictness(self):
        s = ScanSettings.from_section({})
        self.assertEqual(("Scan*.pdf",), s.patterns)
        self.assertEqual(("claude-haiku-5-5", "claude-opus-5-5", "claude-opus-5-5", "claude-fable-5-2", 2200),
                         (s.check_model, s.read_model, s.group_model, s.clarify_model, s.edge))
        self.assertTrue(s.matches("scan2026-01-01_120000.PDF"))
        for bad in ({"kanten": 1}, {"kante": "groß"}, {"muster": "Scan*.pdf"}, {"trenner": "vorher"},
                    {"lese_modell": 3}):
            with self.assertRaises(ConfigError) as caught:
                ScanSettings.from_section(bad)
            self.assertIn(next(iter(bad)), str(caught.exception))

    def test_ledger_totals(self):
        ledger = self.store().ledger
        ledger.append("lesen", "claude-opus-5-5", "a" * 64, "0.05")
        ledger.append("lesen", "claude-opus-5-5", "b" * 64, "0.07")
        ledger.append("pruefen", "claude-haiku-5-5", "c" * 64, "0.001")
        totals = self.store().ledger.totals()
        self.assertEqual((2, Decimal("0.12")), totals[("lesen", "claude-opus-5-5")])
        self.assertEqual(Decimal("0.121"), self.store().ledger.total())
