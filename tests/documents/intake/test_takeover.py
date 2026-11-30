"""'papierkram dokumente uebernehmen': akten/**/dokumente/* and akten/_unsortiert/* into the archive -
presets from the Akte and the name, sources never deleted, idempotent."""
import datetime as dt
import json

from documents.intake.intake_case import IntakeCase

KFZ = "versicherung/beispiel_kfz"


class TakeoverTest(IntakeCase):
    def setUp(self):
        super().setUp()
        self.akte(KFZ)
        docs = self.akten / KFZ / "dokumente"
        self.police = self.pdf(docs / "2022-03-20_police_versicherungsschein.pdf", "Erfundene Police")
        self.beitrag = self.put(docs / "2025-02-15_rechnung_beitrag-2025.txt", "Erfundener Beitrag 2025.\n")
        self.loose = self.put(docs / "Scan 0001.txt", "Erfundener Scan.\n")
        self.other = self.put(self.akten / "_unsortiert" / "2026-10-01_sonstiges_zettel.txt", "Erfundener Zettel.\n")
        self.put(self.akten / KFZ / "akte.toml", "titel = 'x'\n")
        self.put(docs / ".gitkeep", "")
        self.all = [self.police, self.beitrag, self.loose, self.other]

    def test_takeover_presets_and_hints(self):
        out = self.run_ok("dokumente", "uebernehmen")
        self.assertIn("Gunnar, 4 Datei(en): 4 neu im Archiv.", out)
        for path in self.all:
            self.assertTrue(path.exists(), f"{path.name}: sources are never deleted")
        police = self.sidecar(self.sha(self.police)).header
        self.assertEqual((police.akten, police.original), ((KFZ,), "2022-03-20_police_versicherungsschein.pdf"))
        self.assertIn("police", police.tags)
        self.assertNotIn("tags", self.sidecar(self.sha(self.police)).model_owned_fields())
        by_name = {r.file_name: r for r in self.api.requests}
        self.assertEqual(by_name["2022-03-20_police_versicherungsschein.pdf"].hints.date, dt.date(2022, 3, 20))
        self.assertEqual(by_name["2022-03-20_police_versicherungsschein.pdf"].hints.title, "versicherungsschein")
        self.assertTrue(by_name["Scan 0001.txt"].hints.is_empty())
        zettel = self.sidecar(self.sha(self.other)).header
        self.assertEqual((zettel.akten, zettel.tags), ((), ("rechnung",)), "_unsortiert: no Akte, sonstiges: no tag")
        self.assertEqual(self.sidecar(self.sha(self.loose)).header.akten, (KFZ,))

    def test_idempotent(self):
        self.run_ok("dokumente", "uebernehmen")
        calls = len(self.api.requests)
        files = self.store_files()
        data = json.loads(self.run_ok("dokumente", "uebernehmen", "--json"))
        self.assertEqual(data["anzahl"], {"schon im Archiv": 4})
        self.assertEqual(len(self.api.requests), calls)
        self.assertEqual(self.store_files(), files)
        for path in self.all:
            self.assertTrue(path.exists())

    def test_dry_run_and_limit_and_lokal(self):
        before = self.tree()
        out = self.run_ok("dokumente", "uebernehmen", "--dry-run")
        self.assertEqual(self.tree(), before)
        self.assertIn("4 Datei(en)", out)
        self.run_ok("dokumente", "uebernehmen", "--limit", "1", "--lokal")
        self.assertEqual(self.api.requests, [])
        self.assertEqual(len(self.local.requests), 1)
        self.assertEqual(len(self.indexed()), 1)
        self.assertTrue(self.sidecar(self.indexed()[0]).header.nur_lokal)


if __name__ == "__main__":
    import unittest
    unittest.main()
