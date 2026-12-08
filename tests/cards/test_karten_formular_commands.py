"""'papierkram karten formular …', 'karten unterschrift …' and 'karten umbenennen' end to end against a temporary
data dir, with invented forms, sheets and cards."""
import json
import random
import unittest
from unittest import mock

from cards.card_case import NEW_IBAN
from cards.form_pdf_builder import FormPdfBuilder
from cards.signature_sheet_builder import SignatureSheetBuilder
from papierkram.cards.signature.signature_chooser import SignatureChooser
from support.cli_case import CliCase


class KartenFormularCommandsTest(CliCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.cli("init")[0], 0)
        self.ok("karten", "neu", "person", "ich", "vorname=Hans", "nachname=Muster", "rolle=ich", "anrede=Herr",
                "strasse=Musterweg", "hausnummer=3", "plz=12345", "ort=Musterstadt")
        self.ok("karten", "neu", "person", "vater", "vorname=Karl", "nachname=Muster", "rolle=vater")
        self.ok("karten", "neu", "konto", "giro", "bank=Erfundenbank", f"iban={NEW_IBAN}", "bic=TESTDEFFXXX",
                "inhaber=ich")
        self.files = self.tmp / "dateien"
        self.files.mkdir()
        self.form = FormPdfBuilder.sepa().write(self.files / "mandat.pdf")
        builder = SignatureSheetBuilder()
        self.sheet = builder.write_pdf(self.files / "blatt.pdf", [builder.page(upside_down=True)])
        patcher = mock.patch.object(SignatureChooser, "rng_factory", staticmethod(lambda: random.Random(5)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def ok(self, *argv):
        code, out, err = self.cli(*argv)
        self.assertEqual(code, 0, err)
        return out

    def fails(self, *argv):
        code, _out, err = self.cli(*argv)
        self.assertEqual(code, 1, err)
        return err

    def test_fields_and_fill(self):
        data = json.loads(self.ok("karten", "formular", "felder", str(self.form), "--json"))
        self.assertEqual(data["vorlagen"], ["generali_sepa_mandat"])
        bank = next(f for f in data["felder"] if f["name"] == "Bank_Kontoinhaber")
        self.assertEqual((bank["art"], bank["max_laenge"], bank["seite"]), ("text", 30, 1))
        box = next(f for f in data["felder"] if f["name"] == "Check Box2")
        self.assertEqual(box["zustaende"], ["/Ja", "/Off"])

        target = self.files / "fertig.pdf"
        preview = self.ok("karten", "formular", "fuellen", str(self.form), "--nach", str(target), "konto=giro",
                          "Vertrags_Nr=V-1", "--dry-run", "--datum", "08.12.2026")
        self.assertIn("Vorschau", preview)
        self.assertIn("08122026", preview)
        self.assertNotIn(NEW_IBAN, preview.replace(" ", ""), "IBAN masked")
        self.assertFalse(target.exists())
        out = self.ok("karten", "formular", "fuellen", str(self.form), "--nach", str(target), "konto=giro",
                      "Vertrags_Nr=V-1")
        self.assertIn("NICHT unterschrieben", out)
        self.assertTrue(target.is_file())
        err = self.fails("karten", "formular", "fuellen", str(self.form), "--nach", str(self.data / "x.pdf"),
                         "konto=giro", "Vertrags_Nr=V-1")
        self.assertIn("Datenverzeichnis", err)

    def test_signatures_from_sheet_to_signed_form(self):
        err = self.fails("karten", "unterschrift", "blatt", "vater", str(self.sheet))
        self.assertIn("nicht deine", err)
        preview = self.ok("karten", "unterschrift", "blatt", "ich", str(self.sheet), "--drehen", "180", "--dry-run")
        self.assertIn("9 Unterschrift(en) gefunden", preview)
        self.ok("karten", "unterschrift", "blatt", "ich", str(self.sheet), "--drehen", "180")
        listing = json.loads(self.ok("karten", "unterschrift", "liste", "ich", "--json"))
        self.assertEqual(sorted(v["stift"] for v in listing), ["filzstift"] * 2 + ["kuli"] * 7)
        overview = self.files / "uebersicht.png"
        self.assertIn("Übersicht mit 9", self.ok("karten", "unterschrift", "zeigen", "ich", "--uebersicht",
                                                 str(overview)))
        self.assertTrue(overview.is_file())

        out = self.ok("karten", "formular", "fuellen", str(self.form), "--nach", str(self.files / "u.pdf"),
                      "konto=giro", "Vertrags_Nr=V-1", "--unterschrift", "--json")
        result = json.loads(out)
        self.assertTrue(result["unterschrieben"])
        kuli = {v["nr"] for v in listing if v["stift"] == "kuli"}
        self.assertIn(result["unterschrift"]["nr"], kuli)
        text = self.ok("karten", "formular", "fuellen", str(self.form), "--nach", str(self.files / "v.pdf"),
                       "konto=giro", "Vertrags_Nr=V-1", "--unterschrift", "--unterschrift-nr", "1")
        self.assertIn("UNTERSCHRIEBEN mit Nr. 1", text)
        self.assertIn("--unterschrift", self.fails("karten", "formular", "fuellen", str(self.form), "--nach",
                                                   str(self.files / "w.pdf"), "konto=giro", "Vertrags_Nr=V-1",
                                                   "--unterschrift-nr", "1"))

        self.assertIn("filzstift", self.ok("karten", "unterschrift", "stift", "ich", "--nr", "3", "filzstift"))
        self.assertIn("entfernt würden 1", self.ok("karten", "unterschrift", "entfernen", "ich", "--nr", "3"))
        self.ok("karten", "unterschrift", "entfernen", "ich", "--nr", "3", "--ja")
        self.assertEqual(len(json.loads(self.ok("karten", "unterschrift", "liste", "ich", "--json"))), 8)

        self.ok("karten", "umbenennen", "ich", "hans")
        self.assertEqual(len(json.loads(self.ok("karten", "unterschrift", "liste", "hans", "--json"))), 8)
        self.ok("karten", "unterschrift", "entfernen", "hans", "--ja")
        self.assertEqual(json.loads(self.ok("karten", "unterschrift", "liste", "hans", "--json")), [])

    def test_set_single_signature(self):
        picture = self.files / "u.png"
        SignatureSheetBuilder().single().save(picture, dpi=(150, 150))
        self.assertIn("Nr. 1: kuli", self.ok("karten", "unterschrift", "setzen", "ich", "--bild", str(picture)))
        self.assertIn("nicht deine", self.fails("karten", "unterschrift", "setzen", "vater", "--bild", str(picture)))


if __name__ == "__main__":
    unittest.main()
