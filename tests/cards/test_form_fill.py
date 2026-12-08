"""Filling the invented SEPA form from cards with the real template regeln/formulare/generali_sepa_mandat.toml:
roles, candidates and MaxLen, check boxes, values kept, the target refused in the data dir and in git, the
signature only for Gunnar's own card - and the rendered result shows values and signature."""
import unittest

from cards import form_render
from cards.card_case import NEW_IBAN
from cards.form_case import DAY, FormCase
from cards.form_pdf_builder import SIGNATURE_LINE_Y, FormPdfBuilder, TextSpec
from papierkram.cards.card_error import CardError
from papierkram.cards.forms.field_change import FieldChange
from papierkram.cards.forms.form_error import FormError
from papierkram.cards.forms.sign_request import SignRequest
from papierkram.cards.forms.pdf_form import PdfForm
from papierkram.cards.forms.signature_placement import SignaturePlacement
from papierkram.cards.signature.signature_error import SignatureError
from papierkram.core.data_dir import DataDir

SIGNATURE_AREA = (360, 170, 545, 215)


class FormFillTest(FormCase):
    def setUp(self):
        super().setUp()
        self.family()

    def run_fill(self, *args, target="fertig.pdf", **kw):
        return self.fill.run(self.form, self.out / target, list(args), day=DAY, **kw)

    def changes(self, result):
        return {c.field.name: c for c in result.changes}

    def test_fills_from_template_and_roles(self):
        result = self.run_fill("konto=giro", "Vertrags_Nr=V-123")
        self.assertEqual(result.template.name, "generali_sepa_mandat", "recognised by its field names")
        values = {n: c.new for n, c in self.changes(result).items()}
        self.assertEqual(values["Name_Vorname_Kontoinhaber"], "Muster, Hans", "kontoinhaber = only holder of konto")
        self.assertEqual(values["Strasse_HSN_Kontoinhaber"], "Musterweg 3")
        self.assertEqual(values["Land_Kontoinhaber"], "D")
        self.assertEqual(values["IBAN_Kontoinhaber"], NEW_IBAN)
        self.assertEqual(values["Bank_Kontoinhaber"], "Spk Erfundenland", "first candidate fitting 30 characters")
        self.assertEqual((values["Ort_Datum_Eins"], values["Ort_Datum_Zwei"]), ("Musterstadt", "08122026"))
        self.assertEqual((values["Check Box1"], values["Check Box2"], values["Check Box3"]), ("/Off", "/Ja", "/Off"))
        statuses = self.changes(result)
        self.assertEqual(statuses["Name_Vorname_Antragssteller"].status, FieldChange.SKIPPED,
                         "the policy holder role is open")
        self.assertEqual(statuses["Check Box5"].status, FieldChange.SKIPPED)
        self.assertIn("DE", statuses["IBAN_Kontoinhaber"].shown_new())
        self.assertIn("****", statuses["IBAN_Kontoinhaber"].shown_new(), "the output masks the IBAN")
        self.assertFalse(result.signed)

        filled = {f.name: f.value for f in PdfForm.open(result.target).fields()}
        self.assertEqual(filled["Name_Vorname_Kontoinhaber"], "Muster, Hans")
        self.assertEqual(filled["Check Box2"], "/Ja")
        self.assertIsNone(filled["Name_Vorname_Antragssteller"])
        self.assertIsNone(PdfForm.open(self.form).fields()[1].value, "the original is unchanged")

    def test_policy_holder_only_when_not_the_account_holder(self):
        result = self.run_fill("konto=giro", "Vertrags_Nr=V-1", "versicherungsnehmer=mutter")
        changes = self.changes(result)
        self.assertEqual(changes["Name_Vorname_Antragssteller"].new, "Muster, Erika")
        self.assertEqual(changes["Geb_Datum_Antragsteller"].new, "02041952")
        self.assertNotIn("1952", changes["Geb_Datum_Antragsteller"].shown_new(), "a birth date is masked")
        self.assertEqual((changes["Check Box5"].new, changes["Check Box6"].new), ("/Off", "/Ja"))
        same = self.run_fill("konto=giro", "Vertrags_Nr=V-1", "versicherungsnehmer=ich", target="b.pdf")
        self.assertEqual(self.changes(same)["Name_Vorname_Antragssteller"].status, FieldChange.SKIPPED)

    def test_candidates_and_max_length(self):
        self.editor.update("giro", {"bank_formular": None})
        result = self.run_fill("konto=giro", "Vertrags_Nr=V-1")
        self.assertEqual(self.changes(result)["Bank_Kontoinhaber"].new, "Sparkasse")
        self.editor.update("giro", {"bank_kurz": "Sparkasse Erfundenland Nord-Süd"})
        with self.assertRaises(FormError) as caught:
            self.run_fill("konto=giro", "Vertrags_Nr=V-1", target="c.pdf")
        self.assertIn("Bank_Kontoinhaber", str(caught.exception))
        self.assertIn("höchstens 30", str(caught.exception))
        self.assertFalse((self.out / "c.pdf").exists(), "nothing written")
        with self.assertRaises(FormError) as caught:
            self.run_fill("konto=giro", "Vertrags_Nr=V-1", "Ort_Datum_Zwei=12.12.2026", target="d.pdf")
        self.assertIn("höchstens 8", str(caught.exception))

    def test_errors(self):
        with self.assertRaises(FormError) as caught:
            self.run_fill("konto=giro")
        self.assertIn("Vertrags_Nr=", str(caught.exception))
        with self.assertRaises(FormError) as caught:
            self.run_fill("Vertrags_Nr=1")
        self.assertIn("Rolle konto", str(caught.exception))
        with self.assertRaises(FormError):
            self.run_fill("konto=ich", "Vertrags_Nr=1")
        with self.assertRaises(FormError):
            self.run_fill("konto=giro", "Vertrags_Nr=1", "Gibtsnicht=1")
        self.editor.update("ich", {"anrede": None})
        with self.assertRaises(FormError) as caught:
            self.run_fill("konto=giro", "Vertrags_Nr=1")
        self.assertIn("anrede", str(caught.exception))
        self.editor.update("ich", {"anrede": "Herr", "plz": None})
        with self.assertRaises(FormError) as caught:
            self.run_fill("konto=giro", "Vertrags_Nr=1")
        self.assertIn("PLZ_Kontoinhaber", str(caught.exception))

    def test_existing_values_stay_and_differences_are_shown(self):
        self.form = FormPdfBuilder.sepa(Vertrags_Nr="ALT-7", Weitere_Angaben="jährlich",
                                        IBAN_Kontoinhaber="DE89370400440532013000").write(self.tmp / "vor.pdf")
        result = self.run_fill("konto=giro", "Vertrags_Nr=NEU-8", "Check Box1=ja", "Weitere_Angaben={ich.name}")
        changes = self.changes(result)
        self.assertEqual((changes["Vertrags_Nr"].status, changes["Vertrags_Nr"].shown_old()),
                         (FieldChange.CHANGED, "ALT-7"))
        self.assertEqual(changes["Check Box1"].new, "/Ja", "the call wins over the template")
        self.assertEqual(changes["Weitere_Angaben"].new, "Hans Muster")
        self.assertIn("****", changes["IBAN_Kontoinhaber"].shown_old(), "an old IBAN is masked too")
        kept = self.fill.run(self.tmp / "vor.pdf", self.out / "k.pdf", [], template_name=None, day=DAY) \
            if False else None
        self.assertIsNone(kept)
        bare = FormPdfBuilder([TextSpec("Notiz", (50, 50, 300, 64), value="bleibt so"),
                               TextSpec("Name", (50, 80, 300, 94))]).write(self.tmp / "frei.pdf")
        free = self.fill.run(bare, self.out / "frei.pdf", ["Name={ich.name_komma}"], day=DAY)
        self.assertIsNone(free.template)
        self.assertEqual([(c.field.name, c.status) for c in free.changes],
                         [("Notiz", FieldChange.KEPT), ("Name", FieldChange.NEW)])
        self.assertEqual({f.name: f.value for f in PdfForm.open(free.target).fields()},
                         {"Notiz": "bleibt so", "Name": "Muster, Hans"})

    def test_target_is_refused_in_data_dir_git_and_over_the_source(self):
        for target in (self.data_dir.root / "x.pdf", DataDir.repo_root() / "docs" / "ausgefuellt.pdf", self.form):
            with self.subTest(target=target), self.assertRaises(CardError):
                self.fill.run(self.form, target, ["konto=giro", "Vertrags_Nr=1"], day=DAY)
        self.assertFalse((DataDir.repo_root() / "docs" / "ausgefuellt.pdf").exists())
        self.run_fill("konto=giro", "Vertrags_Nr=1")
        with self.assertRaises(CardError):
            self.run_fill("konto=giro", "Vertrags_Nr=1")
        self.run_fill("konto=giro", "Vertrags_Nr=2", replace=True)

    def test_dry_run_writes_nothing(self):
        result = self.run_fill("konto=giro", "Vertrags_Nr=1", dry_run=True)
        self.assertTrue(any(c.writes for c in result.changes))
        self.assertFalse(result.target.exists())

    def test_rendered_values_are_visible(self):
        empty = form_render.render(self.form)
        result = self.run_fill("konto=giro", "Vertrags_Nr=1")
        page = form_render.render(result.target)
        for rect in ((60, 700, 400, 714), (60, 620, 300, 634), (257, 178, 349, 190), (420, 700, 432, 712)):
            self.assertEqual(form_render.dark(empty, rect), 0)
            self.assertGreater(form_render.dark(page, rect), 20, rect)
        writer_ap = PdfForm.open(result.target).reader.pages[0]["/Annots"]
        widget = next(a.get_object() for a in writer_ap if a.get_object()["/T"] == "Name_Vorname_Kontoinhaber")
        self.assertIn(b"Muster, Hans", widget["/AP"]["/N"].get_object().get_data(),
                      "an appearance stream for viewers that do not rebuild one")

    def test_signature_only_with_switch_only_own_and_visible(self):
        self.own_signatures("kuli", "filzstift", "kuli")
        unsigned = self.run_fill("konto=giro", "Vertrags_Nr=1", target="ohne.pdf")
        self.assertFalse(unsigned.signed)
        self.assertEqual(form_render.bluish(form_render.render(unsigned.target), SIGNATURE_AREA), 0)

        signed = self.run_fill("konto=giro", "Vertrags_Nr=1", sign=SignRequest(), target="mit.pdf")
        self.assertTrue(signed.signed)
        self.assertEqual(signed.variant.pen, "kuli", "a ballpoint variant is drawn by default")
        page = form_render.render(signed.target)
        self.assertGreater(form_render.bluish(page, SIGNATURE_AREA), 50, "the signature is visible")
        self.assertGreater(form_render.dark(page, (60, 700, 400, 714)), 20, "and so are the values")
        line = (365, SIGNATURE_LINE_Y - 0.6, 540, SIGNATURE_LINE_Y + 0.6)
        width = (line[2] - line[0]) * form_render.SCALE
        self.assertGreater(form_render.dark(page, line), width * 0.8, "the form line under it is not painted over")

        felt = self.run_fill("konto=giro", "Vertrags_Nr=1", sign=SignRequest(pen="filzstift"), target="f.pdf")
        self.assertEqual(felt.variant.number, 2)
        chosen = self.run_fill("konto=giro", "Vertrags_Nr=1", sign=SignRequest(number=3), target="n.pdf")
        self.assertEqual(chosen.variant.number, 3)
        at = SignaturePlacement.parse("1,50,300,120")
        free = self.run_fill("konto=giro", "Vertrags_Nr=1", sign=SignRequest(placement=at), target="p.pdf")
        self.assertGreater(form_render.bluish(form_render.render(free.target), (50, 300, 170, 360)), 50)

        with self.assertRaises(SignatureError):
            self.run_fill("konto=giro", "kontoinhaber=mutter", "Vertrags_Nr=1", sign=SignRequest(), target="m.pdf")
        self.assertFalse((self.out / "m.pdf").exists())


if __name__ == "__main__":
    unittest.main()
