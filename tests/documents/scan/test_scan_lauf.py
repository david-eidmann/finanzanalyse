"""'papierkram scan lauf' (spine part): which files are feeds, the API gates (lokal/, --lokal, private names,
the bank rule by name) block a feed, duplicates are taken once, quick-inbox feeds leave the inbox only after
the verified ingest while explicit paths stay, a dry run writes nothing, stages that are not built yet are
named. The local analysis is faked (fast); the paid stages are left out here (test_scan_reading). Invented
data only."""
import shutil
from unittest import mock

from documents.scan.scan_spine_case import FakeAnalyser, ScanSpineCase
from papierkram.documents.scan.scan_run import ScanRun

INGEST_ONLY = mock.patch.object(ScanRun, "STAGES", ScanRun.STAGES[:1])
FAKE_LOCAL = mock.patch("papierkram.documents.scan.local.local_analysis.LocalAnalysis", FakeAnalyser)


class CollectAndIngestTest(ScanSpineCase):
    def test_quick_inbox_feeds_lokal_duplicate_and_release(self):
        a = self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=3, seed=0)
        shutil.copyfile(a, self.quick / "Scan2026-01-05_101500_kopie.pdf")
        self.feed(self.quick / "lokal" / "privat", "Scan2026-01-06_080000.pdf", seed=1)
        (self.quick / "brief.pdf").write_bytes(b"%PDF-1.4 kein Scan")
        self.scan.pdf(self.quick / "Scan2026-01-07_text.pdf", [self.scan.text_page()])     # a feed by its shape
        with INGEST_ONLY, FAKE_LOCAL:
            data = self.lauf()
        by_name = {s["datei"].rsplit("/", 1)[-1]: s for s in data["stapel"]}
        self.assertEqual(4, len(by_name))
        self.assertEqual("schnell/Scan2026-01-05_101500.pdf", by_name["Scan2026-01-05_101500_kopie.pdf"]["doppelt_von"])
        self.assertIn("lokal/", by_name["Scan2026-01-06_080000.pdf"]["gesperrt"])
        self.assertIsNone(by_name["Scan2026-01-05_101500.pdf"]["gesperrt"])
        self.assertEqual(["brief.pdf"], self.files_below(self.quick), "every feed left the inbox, the rest stays")
        store = self.store()
        self.assertEqual(3, len(store.feeds()))
        self.assertEqual(3 + 2 + 1, len(store.places()))
        blocked = [f for f in store.feeds() if f.blocked]
        self.assertEqual(["Scan2026-01-06_080000.pdf"], [f.name for f in blocked])
        # a second run: nothing left, nothing new
        with INGEST_ONLY, FAKE_LOCAL:
            again = self.lauf()
        self.assertEqual([], again["stapel"])
        self.assertEqual(3, len(self.store().feeds()))

    def test_explicit_folder_is_copied_and_stays(self):
        folder = self.tmp / "stapel"
        self.feed(folder, "Scan2026-01-05_101500.pdf", seed=0)
        self.feed(folder / "lokal", "Scan2026-01-05_111500.pdf", seed=1)
        before = {p: p.read_bytes() for p in folder.rglob("*.pdf")}
        with INGEST_ONLY, FAKE_LOCAL:
            data = self.lauf(str(folder))
        self.assertEqual(before, {p: p.read_bytes() for p in folder.rglob("*.pdf")}, "explicit paths stay untouched")
        self.assertEqual([], data["entfernt"])
        names = {f.name: f.blocked for f in self.store().feeds()}
        self.assertEqual("", names["Scan2026-01-05_101500.pdf"])
        self.assertIn("lokal/", names["Scan2026-01-05_111500.pdf"])

    def test_gates_private_name_bank_name_and_lokal_flag(self):
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + b'\n[privat]\nnur_lokal = ["Tom"]\n')
        self.feed(self.quick, "Scan2026-01-05_Tom.pdf", seed=0)
        self.feed(self.quick, "Scan2026-01-05_Kontoauszug_3.pdf", seed=1)
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", seed=2)
        with INGEST_ONLY, FAKE_LOCAL:
            data = self.lauf()
        blocked = {s["datei"].rsplit("/", 1)[-1]: s["gesperrt"] for s in data["stapel"]}
        self.assertIn("private", blocked["Scan2026-01-05_Tom.pdf"])
        self.assertIn("Kontoauszug", blocked["Scan2026-01-05_Kontoauszug_3.pdf"])
        self.assertIsNone(blocked["Scan2026-01-05_101500.pdf"])
        self.feed(self.quick, "Scan2026-01-06_101500.pdf", seed=3)
        with INGEST_ONLY, FAKE_LOCAL:
            data = self.lauf("--lokal")
        self.assertIn("--lokal", data["stapel"][0]["gesperrt"])

    def test_dry_run_writes_nothing(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2)
        before = self.files_below(self.data)
        inbox = self.files_below(self.quick)
        with FAKE_LOCAL:
            data = self.lauf("--dry-run", "--bis", "seiten")
        self.assertEqual(inbox, self.files_below(self.quick))
        self.assertFalse((self.data / "scan").exists(), "a dry run writes no cache")
        self.assertEqual([f for f in before if not f.startswith("logs/")],
                         [f for f in self.files_below(self.data) if not f.startswith("logs/")])
        preview = data["vorschau_daten"]
        self.assertEqual((1, 2), (preview["stapel"], preview["seiten"]))
        self.assertEqual({"inhalt": 2}, preview["klassen"])

    def test_stages_not_built_are_named_and_bis_cuts(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf")
        invented = ScanRun.STAGES[:2] + (("erfunden", "papierkram.documents.scan.gibt_es_nicht:Stufe"),) \
            + ScanRun.STAGES[2:]
        with FAKE_LOCAL, mock.patch.object(ScanRun, "STAGES", invented):
            code, out, err = self.cli("scan", "lauf", "--lokal", "--bis", "seiten")
            self.assertEqual(0, code, out + err)
            self.assertNotIn("Noch nicht gebaut", out, "--bis seiten ends before the invented stage")
            code, out, err = self.cli("scan", "lauf", "--lokal")
            self.assertEqual(0, code, out + err)
            self.assertIn("Noch nicht gebaut: erfunden, ordnen, kopf, ablegen, bereich, pruefseite", out)
        self.feed(self.quick, "Scan2026-01-06_101500.pdf", seed=2)
        with FAKE_LOCAL:
            data = self.lauf("--lokal", "--bis", "seiten")
        self.assertEqual(["aufnehmen", "lesen"], data["schritte"])
        with FAKE_LOCAL:
            data = self.lauf("--lokal", "--bis", "gruppen")
        self.assertEqual(["aufnehmen", "lesen", "ordnen", "kopf"], data["schritte"])
        self.assertEqual([], data["nicht_gebaut"])

    def test_stand(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2)
        with INGEST_ONLY, FAKE_LOCAL:
            self.lauf()
        code, out, err = self.cli("scan", "stand")
        self.assertEqual(0, code, err)
        self.assertIn("1 Stapel, 2 Seiten", out)
        self.assertIn("noch zu lesen: 2", out)
