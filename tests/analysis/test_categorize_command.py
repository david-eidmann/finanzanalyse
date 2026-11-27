import json

from analysis.category_fixture import CategoryFixture
from support.cli_case import CliCase


class CategorizeCommandTest(CliCase):
    """finanz categorize end to end, with [analysis] regeln pointing to an invented regeln/ folder"""

    def setUp(self):
        super().setUp()
        self.assertEqual(self.finanz("init")[0], 0)
        self.f = CategoryFixture(self.tmp, self.data / "finanz.db")
        self.addCleanup(self.f.db.close)
        settings = self.data / "settings.toml"
        root = str(self.f.root.path).replace("\\", "/")
        settings.write_bytes(settings.read_bytes() + f'\n[analysis]\nregeln = "{root}"\n'.encode())
        self.kfz = self.f.booking(-30000, "Musterversicherung AG", purpose="Beitrag Kfz 2026")
        self.bread = self.f.booking(-450, "Backstube Muster", purpose="Kartenzahlung Filiale 3")
        self.other = self.f.booking(-9900, "Irgendwer", purpose="Erstattung fuer das Fest am Wochenende im Juli")

    def ok(self, *argv) -> str:
        code, out, err = self.finanz("categorize", *argv)
        self.assertEqual(code, 0, err)
        return out

    def test_summary(self):
        out = self.ok()
        self.assertIn("Gunnar, 3 Buchungen kategorisiert: 2 per Regel, 0 manuell, 1 unklar (33,3 % der Buchungen", out)
        self.assertIn("Irgendwer", out)
        self.assertIn("Regeln ohne Treffer (3): Rate, Eigene Konten, Markt", out)

    def test_json(self):
        data = json.loads(self.ok("--json"))
        self.assertEqual((data["bookings"], data["unclear"], data["unclear_volume_cents"]), (3, 1, 9900))
        self.assertEqual(data["by_rule"]["Kfz Muster"], 1)

    def test_explain(self):
        out = self.ok("--explain", str(self.bread))
        self.assertIn(f"Buchung {self.bread} vom 02.03.2026", out)
        self.assertIn("Regel Nr. 4 'Bäcker' -> Kategorie 'Lebensmittel/Bäcker'", out)
        self.assertIn("Ebenfalls passend", out)
        self.assertIn("'Markt'", out)
        self.assertIn("Ergebnis: 'Lebensmittel/Bäcker'.", out)

    def test_set_and_unset(self):
        out = self.ok("--set", str(self.other), "Versicherung/Kfz")
        self.assertIn(f"Buchung {self.other} steht jetzt manuell in 'Versicherung/Kfz'", out)
        self.assertIn("0 unklar", self.ok())
        self.assertIn("Manuell zugeordnet: 'Versicherung/Kfz'", self.ok("--explain", str(self.other)))
        out = self.ok("--unset", str(self.other))
        self.assertIn("steht jetzt in 'Unklar'", out)
        self.assertIn("hatte keine manuelle Zuordnung", self.ok("--unset", str(self.other)))

    def test_set_unknown_path_lists_close_matches(self):
        code, out, err = self.finanz("categorize", "--set", str(self.other), "Versicherung/KFZ")
        self.assertEqual(code, 1)
        self.assertIn("Kategorie 'Versicherung/KFZ' gibt es nicht", err)
        self.assertIn("Versicherung/Kfz", err)

    def test_unknown_booking(self):
        code, out, err = self.finanz("categorize", "--explain", "999")
        self.assertEqual(code, 1)
        self.assertIn("Buchung 999 gibt es nicht", err)

    def test_unclear_list(self):
        out = self.ok("--unclear", "5")
        self.assertIn("1 unklare Buchungen", out)
        line = next(x for x in out.splitlines() if x.strip().startswith(str(self.other)))
        self.assertIn("Irgendwer", line)
        self.assertIn("02.03.2026", line)
        self.assertIn("-99,00 €", line)
        self.assertTrue(line.endswith("Erstattung fuer das Fest am Wochenende im Juli"[:60]))

    def test_broken_rule_file_is_an_error(self):
        self.f.write(rules='[[regel]]\nname = "X"\nkategorie = "Lebensmittel"\nzweck = "(("\n')
        code, out, err = self.finanz("categorize")
        self.assertEqual(code, 1)
        self.assertIn("regeln.toml", err)
        self.assertIn("'zweck'", err)
