"""The demo archive (real intake pipeline, fake transcriber) served by the real site: every route answers, the
numbers match what the archive holds, originals of all three types come back, the duplicates job finds the
invented look-alike pair."""
import json
import time
import unittest

from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.documents.archive.tag_catalog import TagCatalog
from ui.demo_archive import SHEET_TEXT, XSS_TEXT, DemoArchive
from ui.ui_case import UiCase


class DemoArchiveTest(UiCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def setUp(self):
        super().setUp()
        self.demo = DemoArchive(self.tmp / "demo" / "daten").build()
        catalog = TagCatalog.from_file(DataDir.repo_root() / "regeln" / TagCatalog.FILE_NAME)
        self.start_server(data_dir=DataDir(self.demo.data), catalog=lambda: catalog)

    def get(self, path):
        status, headers, body = self.request(path)
        self.assertEqual(status, 200, (path, body[:300]))
        return json.loads(body) if path.startswith("/api/") else (headers, body)

    def test_every_route_on_the_demo_archive(self):
        ids = self.demo.ids
        overview = self.get("/api/uebersicht")
        self.assertGreaterEqual(overview["zahlen"]["papiere"], 38)
        self.assertEqual(overview["zahlen"]["fassungen"], len(ids) - overview["zahlen"]["papiere"])
        self.assertEqual({o["art"] for o in overview["nach_herkunft"]} - {"ohne"}, {"mail", "datei", "eingang"})
        self.assertEqual({a["akte"] for a in overview["nach_akte"]}, {"haus/beispiel_strom", "versicherung/beispiel_kfz"})
        self.assertGreaterEqual(overview["zahlen"]["ueberfaellig"], 2)
        filters = self.get("/api/filter")
        self.assertGreaterEqual(len(filters["absender"]), 9)
        self.assertGreaterEqual(len(filters["jahre"]), 4)
        listed = self.get("/api/dokumente?groesse=10&seite=2")
        self.assertEqual((listed["seite"], len(listed["treffer"])), (2, 10))
        strom = self.get(f"/api/dokument/{ids['strom_2026']}")
        self.assertEqual([f["id"] for f in strom["papier"]["fassungen"]], [ids["strom_2026_scan"]])
        self.assertIn("<!-- Seite 3 -->", strom["text"])
        xss = self.get(f"/api/dokument/{ids['formular']}")
        self.assertEqual(xss["text"].strip(), XSS_TEXT.strip())
        mail = self.get(f"/api/dokument/{ids['kfz_2026']}")
        self.assertTrue(mail["dokument"]["herkunft_zeilen"][0].startswith("Mail vom 20.11.2026"))
        deadlines = self.get("/api/fristen?alle=1")
        self.assertIn("erledigt", {e["status"] for e in deadlines["eintraege"]})
        for name, content_type in (("strom_2026", "application/pdf"), ("foto", "image/png"),
                                   ("notiz", "text/plain; charset=utf-8")):
            headers, body = self.get(f"/original/{ids[name]}")
            self.assertEqual(self.header(headers, "Content-Type"), content_type)
            self.assertTrue(body)
        for name, label in (("haushalt_xlsx", "Excel-Tabelle"), ("bestaetigung_html", "HTML-Seite")):
            with self.subTest(name):    # other types: a download with the strict headers, never shown inline
                headers, body = self.get(f"/original/{ids[name]}")
                self.assertEqual(self.header(headers, "Content-Type"), "application/octet-stream")
                self.assertTrue(self.header(headers, "Content-Disposition").startswith('attachment; filename="'))
                self.assertEqual(self.header(headers, "X-Content-Type-Options"), "nosniff")
                self.assertEqual(self.header(headers, "Content-Security-Policy"),
                                 "default-src 'none'; frame-ancestors 'self'")
                doc = self.get(f"/api/dokument/{ids[name]}")
                self.assertEqual((doc["dokument"]["dateiart"], doc["dokument"]["anzeigbar"]), (label, False))
        self.assertIn(SHEET_TEXT.splitlines()[0], self.get(f"/api/dokument/{ids['haushalt_xlsx']}")["text"])
        self.assertTrue(self.get(f"/api/dokument/{ids['strom_2026']}")["dokument"]["anzeigbar"])
        sources = self.get("/api/nicht_aufgenommen")["quellen"]
        self.assertTrue(sources["verfuegbar"])
        self.assertLessEqual(set(DemoArchive.NOT_FILED), {e["name"] for e in sources["eintraege"]})
        self.assertGreaterEqual(self.get("/api/app")["nicht_aufgenommen"]["gescheitert"], 3)
        self.get("/api/dubletten/berechnen")
        deadline = time.monotonic() + 30
        while (state := self.get("/api/dubletten"))["status"] == "laeuft" and time.monotonic() < deadline:
            time.sleep(0.1)
        self.assertEqual(state["status"], "fertig", state.get("fehler"))
        pairs = {frozenset((p["a"]["id"], p["b"]["id"])) for p in state["ergebnis"]["paare"]}
        self.assertIn(frozenset((ids["funk_digital"], ids["funk_scan"])), pairs)
        self.assertEqual(len(state["gruppen"]), 1)


if __name__ == "__main__":
    unittest.main()
