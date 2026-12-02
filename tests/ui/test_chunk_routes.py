"""The chunk label (bereich) on the page's data routes: shown on a paper (list row and detail), its
choices in /api/filter (the chunks present plus 'offen'), filtered by /api/dokumente?bereich=...; the
scan provenance in the detail lines."""
import datetime as dt

from papierkram.documents.archive.provenance import Provenance
from ui.data_case import DataCase


class ChunkRoutesTest(DataCase):
    def setUp(self):
        super().setUp()
        self.build()
        self.start_server()

    def build(self):
        super().build()
        self.v1 = self.put(b"%PDF v1", slug="v1", name="V1.pdf", datum=dt.date(2026, 6, 1), titel="Brief V1",
                           bereich="V1", bereich_text="Vogler Ordner", scan_hinweis="Seite 2 fehlt",
                           herkunft=(Provenance.scan("Scan1.pdf", "3-5,7", dt.datetime(2026, 12, 1, 9)),),
                           text="Brief aus dem Stapel")
        self.v1b = self.put(b"%PDF v1b", slug="v1b", name="V1b.pdf", datum=dt.date(2026, 6, 2), titel="Brief v1b",
                            bereich="v1", text="Noch ein Brief")
        self.open = self.put(b"%PDF offen", slug="offen", name="Offen.pdf", datum=dt.date(2026, 6, 3),
                             titel="Brief offen", bereich_offen=True, text="Offener Brief")
        self.index().refresh()

    def ids(self, **params) -> set[str]:
        status, data = self.get("/api/dokumente", **params)
        self.assertEqual(status, 200, data)
        return {t["id"] for t in data["treffer"]}

    def test_filter_choices(self):
        _, data = self.get("/api/filter")
        self.assertEqual(data["bereiche"], [{"bereich": "V1", "titel": "V1 Vogler Ordner", "anzahl": 2}])
        self.assertEqual(data["bereich_offen"], 1)
        self.assertIn("scan", {h["art"] for h in data["herkunft"]})

    def test_filter_and_row(self):
        self.assertEqual(self.ids(bereich="v1"), {self.v1.sha256, self.v1b.sha256})
        self.assertEqual(self.ids(bereich="offen"), {self.open.sha256})
        self.assertEqual(self.ids(bereich="X9"), set())
        self.assertEqual(self.ids(herkunft="scan"), {self.v1.sha256})
        _, data = self.get("/api/dokumente", bereich="V1", sort="datum_auf")
        self.assertEqual([t["bereich"] for t in data["treffer"]], ["V1 Vogler Ordner", "v1"])
        _, data = self.get("/api/dokumente", bereich="offen")
        self.assertEqual(data["treffer"][0]["bereich"], "offen")

    def test_detail(self):
        _, data = self.get(f"/api/dokument/{self.v1.sha256}")
        d = data["dokument"]
        self.assertEqual((d["bereich"], d["bereich_text"], d["bereich_offen"], d["scan_hinweis"]),
                         ("V1", "Vogler Ordner", False, "Seite 2 fehlt"))
        self.assertEqual(d["herkunft_zeilen"], ["Scan Scan1.pdf, Seiten 3-5,7 (gescannt 01.12.2026 09:00)"])
