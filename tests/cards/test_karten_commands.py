"""'papierkram karten …' end to end against a temporary data dir."""
import json
import unittest

from cards.card_case import NEW_IBAN, OLD_IBAN
from papierkram.banking.repository import BankingRepository
from papierkram.core.data_dir import DataDir
from papierkram.db.database import Database
from support.cli_case import CliCase


class KartenCommandsTest(CliCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.cli("init")[0], 0)

    def ok(self, *argv):
        code, out, err = self.cli(*argv)
        self.assertEqual(code, 0, err)
        return out

    def test_cards_lifecycle(self):
        out = self.ok("karten", "neu", "person", "vater", "vorname=Hans", "nachname=Muster", "rolle=vater",
                      "geburtsdatum=01.03.1950", "aliase=H. Muster,Hansi", "rentennummer=12 345")
        self.assertIn("Zusatzfelder (nicht geprüft): rentennummer", out)
        self.ok("karten", "neu", "konto", "giro", f"iban={NEW_IBAN}", f"alte_iban={OLD_IBAN}", "inhaber=vater",
                "bank=Sparkasse Erfundenland")
        self.assertTrue((self.data / "karten" / "personen" / "vater.toml").is_file())

        listing = self.ok("karten", "liste")
        self.assertIn("vater", listing)
        self.assertNotIn(NEW_IBAN[4:18], listing.replace(" ", ""), "the list masks the IBAN")
        self.assertEqual([c["kuerzel"] for c in json.loads(self.ok("karten", "liste", "--art", "konto", "--json"))],
                         ["giro"])

        self.assertEqual(self.ok("karten", "zeigen", "vater", "--feld", "geburtsdatum", "--format", "tt.mm.jjjj"),
                         "01.03.1950\n")
        self.assertEqual(self.ok("karten", "zeigen", "giro", "--feld", "inhaber_namen"), "Hans Muster\n")
        shown = self.ok("karten", "zeigen", "vater")
        self.assertIn("Zusatzfelder:", shown)
        self.assertIn("name_komma", shown)
        data = json.loads(self.ok("karten", "zeigen", "giro", "--json"))
        self.assertEqual((data["felder"]["iban"], data["felder"]["alte_iban"]), (NEW_IBAN, [OLD_IBAN]))

        self.assertIn("geändert: mail", self.ok("karten", "setzen", "vater", "mail=hans@example.org"))
        self.assertIn("geändert: mail", self.ok("karten", "setzen", "vater", "mail="))
        code, _out, err = self.cli("karten", "setzen", "vater", "geburtsdatum=gestern")
        self.assertEqual(code, 1)
        self.assertIn("Feld 'geburtsdatum'", err)

        hits = json.loads(self.ok("karten", "suche", "--json", "Herr", "Muster,", "Hans"))
        self.assertEqual([(h["kuerzel"], h["staerke"]) for h in hits], [("vater", "stark")])
        mail = self.tmp / "mail.txt"
        mail.write_text(f"Bitte buchen Sie von {OLD_IBAN} ab.", encoding="utf-8")
        self.assertIn("alte IBAN", self.ok("karten", "suche", "--datei", str(mail)))

        code, _out, err = self.cli("karten", "entfernen", "vater")
        self.assertEqual(code, 1)
        self.assertIn("Inhaber von giro", err)
        self.assertIn("Löschen mit", self.ok("karten", "entfernen", "giro"))
        self.assertTrue((self.data / "karten" / "konten" / "giro.toml").is_file(), "preview deletes nothing")
        self.ok("karten", "entfernen", "giro", "--ja")
        self.ok("karten", "entfernen", "vater", "--ja")
        self.assertIn("noch keine Karte", self.ok("karten", "liste"))

    def test_konten_abgleich(self):
        db = Database(DataDir(self.data).db_path)
        try:
            account = db.execute("INSERT INTO account (bank, account_number, kind, name, storage_key) "
                                 "VALUES ('Sparkasse', '4711', 'giro', 'Girokonto', 'sparkasse/4711')").lastrowid
            BankingRepository(db).note_iban(account, OLD_IBAN, "2020-01-01", "2024-05-31")
        finally:
            db.close()
        out = self.ok("karten", "konten-abgleich", "--dry-run")
        self.assertIn("1 neu", out)
        self.assertIn("Vorschau", out)
        self.assertFalse((self.data / "karten").exists())
        self.ok("karten", "konten-abgleich")
        result = json.loads(self.ok("karten", "konten-abgleich", "--json"))
        self.assertEqual([k["status"] for k in result["konten"]], ["unveraendert"])
        self.assertEqual(self.ok("karten", "zeigen", "sparkasse_giro", "--feld", "iban"), OLD_IBAN + "\n")

    def test_unknown_card_and_format_without_field(self):
        code, _out, err = self.cli("karten", "zeigen", "niemand")
        self.assertEqual(code, 1)
        self.assertIn("keine Karte 'niemand'", err)
        self.ok("karten", "neu", "person", "ich", "vorname=Max")
        self.assertEqual(self.cli("karten", "zeigen", "ich", "--format", "iso")[0], 2)
        code, _out, err = self.cli("karten", "suche")
        self.assertEqual(code, 1)
        self.assertIn("kein Text", err)


if __name__ == "__main__":
    unittest.main()
