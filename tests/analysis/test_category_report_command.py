import json

from analysis.category_fixture import CategoryFixture
from support.cli_case import CliCase


class CategoryReportCommandTest(CliCase):
    """finanz report --kategorie end to end on an invented data dir (rules from an invented regeln/ folder)"""

    def setUp(self):
        super().setUp()
        self.assertEqual(self.finanz("init")[0], 0)
        self.f = CategoryFixture(self.tmp, self.data / "finanz.db")
        self.addCleanup(self.f.db.close)
        settings = self.data / "settings.toml"
        regeln = str(self.f.root.path).replace("\\", "/")
        settings.write_bytes(settings.read_bytes() + f'\n[analysis]\nregeln = "{regeln}"\n'.encode())
        for month in range(1, 11):
            self.f.booking(-450, "Backstube Muster", purpose="Kartenzahlung", day=f"2026-{month:02d}-12")
        self.f.booking(-2500, "Frischmarkt Beispiel", purpose="Einkauf", day="2026-04-20")

    def test_writes_the_category_page(self):
        code, out, err = self.finanz("report", "--kategorie", "lebensmittel", "--stichtag", "2026-11-27")
        self.assertEqual(code, 0, err)
        files = [p.name for p in (self.data / "reports").iterdir()]
        self.assertEqual(files, ["kategorie_lebensmittel_2026-11-27.html"])
        self.assertIn("Gunnar, der Bericht zu Lebensmittel steht in", out)
        html = (self.data / "reports" / files[0]).read_text(encoding="utf-8")
        self.assertIn("Backstube Muster", html)
        self.assertIn("70,00 €", html)            # 10 x 4,50 + 25,00

    def test_json(self):
        code, out, err = self.finanz("report", "--kategorie", "Lebensmittel", "--json", "--stichtag", "2026-11-27")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["category"]["parts"], ["Bäcker", "Lebensmittel (ohne Unterkategorie)"])
        self.assertEqual(data["summary"]["total_cents"], 7000)
        self.assertEqual(len(data["months"]), 10)
        self.assertFalse((self.data / "reports").exists())

    def test_unknown_category_lists_the_valid_ones(self):
        code, _, err = self.finanz("report", "--kategorie", "Essen")
        self.assertNotEqual(code, 0)
        self.assertIn("Lebensmittel", err)
        self.assertIn("Versicherung", err)
        self.assertFalse((self.data / "reports").exists())
