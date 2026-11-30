"""papierkram findings and papierkram recurring end to end, with [analysis] regeln and [akten] verzeichnis
pointing to invented folders."""
import json

from analysis.category_fixture import CategoryFixture
from support.cli_case import CliCase


class FindingCommandsCase(CliCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.cli("init")[0], 0)
        self.f = CategoryFixture(self.tmp, self.data / "finanz.db")
        self.addCleanup(self.f.db.close)
        (self.tmp / "akten").mkdir()
        settings = self.data / "settings.toml"
        regeln, akten = (str(p).replace("\\", "/") for p in (self.f.root.path, self.tmp / "akten"))
        settings.write_bytes(settings.read_bytes()
                             + f'\n[analysis]\nregeln = "{regeln}"\n[akten]\nverzeichnis = "{akten}"\n'.encode())
        for i in range(30):
            year, month = divmod(2024 * 12 + i, 12)
            self.f.booking(-3000 if i < 24 else -3900, "Musterversicherung AG", day=f"{year}-{month + 1:02d}-03")
        self.big = self.f.booking(-250000, "Herr Muster", purpose="Danke", day="2026-05-20")

    def ok(self, *argv) -> str:
        code, out, err = self.cli(*argv)
        self.assertEqual(code, 0, err + out)
        return out


class FindingsCommandTest(FindingCommandsCase):
    def test_list(self):
        out = self.ok("findings")
        self.assertIn("Gunnar, 3 Auffälligkeiten", out)
        self.assertIn("Musterversicherung AG: +30 % seit 01/2026", out)
        self.assertIn("Große Einzelzahlung: Herr Muster: 2.500,00 € am 20.05.2026", out)
        self.assertIn("papierkram findings unklar", out)

    def test_detail_by_rank_shows_evidence(self):
        out = self.ok("findings", "1")
        self.assertIn("Gunnar, Auffälligkeit 1", out)
        self.assertIn("Belege (", out)
        self.assertIn("Schlüssel: ", out)

    def test_decide_and_reopen(self):
        key = json.loads(self.ok("findings", "--json"))[0]["key"]
        self.assertIn("ist jetzt gewollt", self.ok("findings", key, "--decide", "gewollt", "--note", "so gewollt"))
        self.assertNotIn(f"papierkram findings {key}\n", self.ok("findings"))
        listed = json.loads(self.ok("findings", "--all", "--json"))
        self.assertEqual((listed[-1]["key"], listed[-1]["decision"], listed[-1]["note"]), (key, "gewollt", "so gewollt"))
        self.assertIn("[gewollt]", self.ok("findings", "--all"))
        self.assertIn("wieder offen", self.ok("findings", key, "--decide", "offen"))
        self.assertIsNone(json.loads(self.ok("findings", key, "--json"))["decision"])

    def test_json_detail_has_evidence(self):
        data = json.loads(self.ok("findings", "unklar", "--json"))
        self.assertEqual(data["kind"], "unklar")
        self.assertEqual([e["id"] for e in data["evidence"]], [self.big])

    def test_unknown_key_and_decide_without_key(self):
        code, _, err = self.cli("findings", "gibtsnicht")
        self.assertEqual(code, 1)
        self.assertIn("gibt es nicht", err)
        code, _, err = self.cli("findings", "--decide", "gewollt")
        self.assertEqual(code, 1)
        self.assertIn("Schlüssel", err)


class RecurringCommandTest(FindingCommandsCase):
    def test_table(self):
        out = self.ok("recurring")
        self.assertIn("laufende regelmäßige Abbuchungen ohne eigene Umbuchungen: 1 mit zusammen 468,00 € pro Jahr", out)
        self.assertIn("Musterversicherung AG", out)

    def test_one_series(self):
        out = self.ok("recurring", "--key", "1")
        self.assertIn("Preisstufe 03.01.2026: 30,00 € → 39,00 € (+30,0 %)", out)
        self.assertEqual(out.count("Musterversicherung") >= 1, True)
        data = json.loads(self.ok("recurring", "--key", "1", "--json"))
        self.assertEqual(len(data["bookings"]), 30)

    def test_json(self):
        data = json.loads(self.ok("recurring", "--json"))
        self.assertEqual([(s["counterparty"], s["annual_cents"]) for s in data], [("Musterversicherung AG", 46800)])
