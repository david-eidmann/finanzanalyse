import json

from analysis.category_fixture import CategoryFixture
from contracts.sample_akte import SAMPLE_TOML
from support.cli_case import CliCase


class ReportCommandTest(CliCase):
    """finanz report end to end on an invented data dir (rules from an invented regeln/ folder)"""

    def setUp(self):
        super().setUp()
        self.assertEqual(self.finanz("init")[0], 0)
        self.f = CategoryFixture(self.tmp, self.data / "finanz.db")
        self.addCleanup(self.f.db.close)
        self.akten = self.tmp / "akten"
        self.akten.mkdir()
        settings = self.data / "settings.toml"
        regeln, akten = (str(p).replace("\\", "/") for p in (self.f.root.path, self.akten))
        settings.write_bytes(settings.read_bytes()
                             + f'\n[analysis]\nregeln = "{regeln}"\n[akten]\nverzeichnis = "{akten}"\n'.encode())
        for month in range(1, 11):
            self.f.booking(-30000, "Musterversicherung AG", purpose="Beitrag Kfz", day=f"2026-{month:02d}-02")
            self.f.booking(-450, "Backstube Muster", purpose="Kartenzahlung", day=f"2026-{month:02d}-12")
        self.f.booking(-9900, "Irgendwer", purpose="Erstattung", day="2026-06-20")

    def test_writes_one_html_file(self):
        code, out, err = self.finanz("report", "--stichtag", "2026-11-27")
        self.assertEqual(code, 0, err)
        files = list((self.data / "reports").iterdir())
        self.assertEqual([p.name for p in files], ["finanzbericht_2026-11-27.html"])
        self.assertIn("Gunnar, der Finanzbericht steht in", out)
        self.assertIn(str(files[0]), out)
        html = files[0].read_text(encoding="utf-8")
        self.assertIn("<h2>Versicherungen</h2>", html)
        self.assertIn("Musterversicherung AG", html)

    def test_json(self):
        code, out, err = self.finanz("report", "--json", "--stichtag", "2026-11-27")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["today"], "2026-11-27")
        self.assertEqual(set(data), {"title", "generated_at", "today", "summary", "findings", "recurring",
                                     "insurance", "position", "coverage"})
        self.assertFalse((self.data / "reports").exists())

    def test_bad_day(self):
        code, _, err = self.finanz("report", "--stichtag", "27.11.2026")
        self.assertNotEqual(code, 0)
        self.assertIn("JJJJ-MM-TT", err)

    def test_sees_a_changed_akte_without_akten_sync(self):
        akte = self.akten / "versicherung" / "hausrat_beispiel" / "akte.toml"
        akte.parent.mkdir(parents=True)
        akte.write_text(SAMPLE_TOML, encoding="utf-8")
        code, out, err = self.finanz("report", "--json", "--stichtag", "2026-11-27")
        self.assertEqual(code, 0, err)
        self.assertIn("Hausrat Beispielstraße", out)
        akte.write_text(SAMPLE_TOML.replace("Hausrat Beispielstraße", "Hausrat Musterweg"), encoding="utf-8")
        code, out, err = self.finanz("report", "--json", "--stichtag", "2026-11-27")
        self.assertEqual(code, 0, err)
        self.assertIn("Hausrat Musterweg", out)
        self.assertNotIn("Hausrat Beispielstraße", out)
