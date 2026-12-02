"""The classification in the page's JSON: wichtigkeit / kategorie / kategorie_titel in the paper rows and the
document, the catalogue in /api/filter, the filters wichtig_ab and kategorie and the sort wichtigkeit_ab of
/api/dokumente (invented archive, real server, temporary data dir); and the controls in the real page.html."""
import datetime as dt
import unittest

from documents.archive.archive_case import header_for
from papierkram.documents.classification.classification import Classification
from papierkram.documents.classification.classification_rules import ClassificationRules
from papierkram.documents.classification.classification_stamp import ClassificationStamp
from papierkram.core.data_dir import DataDir
from papierkram.ui.page import Page
from ui.data_case import DataCase

DAY = dt.date(2026, 11, 20)


class ClassificationUiTest(DataCase):
    def setUp(self):
        super().setUp()
        self.rules = ClassificationRules.from_file(DataDir.repo_root() / "regeln" / ClassificationRules.FILE_NAME)
        self.high = self.add(b"high", "Lohnbescheinigung", Classification(8, "steuer", "lohnsteuer"), "api")
        self.low = self.add(b"low", "Werbung Pizza", Classification(2, "wohnen", "versorgung"), "api")
        self.hand = self.add(b"hand", "Bescheid", Classification(9, "steuer", "einkommensteuer"), None)
        self.plain = self.add(b"plain", "Ohne Einstufung", None)
        self.index().refresh()
        self.start_server(classification=lambda: self.rules)

    def add(self, content, title, classification, source=None):
        header = header_for(content, datum=DAY, titel=title, absender="Beispiel AG")
        if classification is not None and source == "api":
            header = ClassificationStamp.program(header, classification, "api", "modell-x", DAY)
        elif classification is not None:
            header = ClassificationStamp.hand(header, wichtigkeit=classification.wichtigkeit,
                                              kategorie=classification.kategorie,
                                              unterkategorie=classification.unterkategorie)
        return self.store.add(self.source(content, f"{title}.pdf"), header, f"Text {title}", title.lower().replace(" ", "-"))

    def titles(self, data) -> list[str]:
        return [t["titel"] for t in data["treffer"]]

    def test_rows_carry_the_classification_and_its_title(self):
        _, data = self.get("/api/dokumente", sort="wichtigkeit_ab", groesse=100)
        rows = {t["titel"]: t for t in data["treffer"]}
        self.assertEqual((rows["Lohnbescheinigung"]["wichtigkeit"], rows["Lohnbescheinigung"]["kategorie"],
                          rows["Lohnbescheinigung"]["unterkategorie"], rows["Lohnbescheinigung"]["kategorie_titel"]),
                         (8, "steuer", "lohnsteuer", "Steuer / Lohnsteuer"))
        none = rows["Ohne Einstufung"]
        self.assertEqual((none["wichtigkeit"], none["kategorie"], none["kategorie_titel"]), (None, None, None))
        self.assertEqual(data["sort"], "wichtigkeit_ab")
        self.assertEqual(self.titles(data)[:3], ["Bescheid", "Lohnbescheinigung", "Werbung Pizza"])

    def test_document_carries_the_classification(self):
        _, data = self.get(f"/api/dokument/{self.high.sha256}")
        d = data["dokument"]
        self.assertEqual((d["wichtigkeit"], d["kategorie"], d["unterkategorie"], d["einstufung"], d["kategorie_titel"]),
                         (8, "steuer", "lohnsteuer", "api", "Steuer / Lohnsteuer"))
        _, data = self.get(f"/api/dokument/{self.hand.sha256}")
        self.assertIn("wichtigkeit", data["dokument"]["einstufung_hand"])

    def test_filter_lists_the_catalogue(self):
        _, data = self.get("/api/filter")
        keys = [k["kategorie"] for k in data["kategorien"]]
        self.assertIn("steuer", keys)
        self.assertIn("steuer/lohnsteuer", keys)
        titles = {k["kategorie"]: k["titel"] for k in data["kategorien"]}
        self.assertEqual(titles["steuer/lohnsteuer"], "Steuer / Lohnsteuer")

    def test_filter_by_importance_and_category(self):
        _, data = self.get("/api/dokumente", wichtig_ab=8, groesse=100)
        self.assertEqual(sorted(self.titles(data)), ["Bescheid", "Lohnbescheinigung"])
        _, data = self.get("/api/dokumente", kategorie="steuer", groesse=100)
        self.assertEqual(sorted(self.titles(data)), ["Bescheid", "Lohnbescheinigung"])
        _, data = self.get("/api/dokumente", kategorie="steuer/lohnsteuer", groesse=100)
        self.assertEqual(self.titles(data), ["Lohnbescheinigung"])
        _, data = self.get("/api/dokumente", kategorie="steuer", wichtig_ab=9, q="Text", groesse=100)
        self.assertEqual(self.titles(data), ["Bescheid"])

    def test_bad_values_are_400(self):
        status, data = self.get("/api/dokumente", kategorie="gibtsnicht")
        self.assertEqual(status, 400)
        self.assertIn("steuer/lohnsteuer", data["fehler"])
        for value in ("0", "11", "x"):
            status, _ = self.get("/api/dokumente", wichtig_ab=value)
            self.assertEqual(status, 400, value)

    def test_real_page_has_the_controls(self):
        html = Page.load().html
        for needle in ("wichtig_ab", "f-kategorie", "wichtigkeit_ab", "kategorie_titel"):
            self.assertIn(needle, html)


if __name__ == "__main__":
    unittest.main()
