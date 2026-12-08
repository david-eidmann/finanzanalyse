"""Form templates: the committed Generali template reads cleanly, a faulty template names file and entry, a
template is recognised by its field names, value expressions."""
import unittest

from papierkram.analysis.rules_root import RulesRoot
from papierkram.cards.forms.form_error import FormError
from papierkram.cards.forms.form_templates import FormTemplates
from papierkram.cards.forms.value_expression import ValueExpression
from papierkram.core.data_dir import DataDir
from support.scratch_dirs import TempDirTestCase

GOOD = """
[vorlage]
titel = "Test"
[rollen.person]
art = "person"
[felder]
Name = ["{person.name_komma}", "{person.nachname}"]
Datum = "{heute:tt.mm.jjjj}"
[ankreuzen]
Herr = { wenn = "person.anrede", ist = "Herr" }
"""


class FormTemplatesTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.folder = self.tmp / "formulare"
        self.folder.mkdir()

    def write(self, name, text):
        (self.folder / f"{name}.toml").write_text(text, encoding="utf-8")

    def test_the_committed_templates_read(self):
        real = FormTemplates(DataDir.repo_root() / RulesRoot.DIR_NAME / FormTemplates.DIR_NAME).all()
        sepa = next(t for t in real if t.name == "generali_sepa_mandat")
        self.assertEqual(sepa.required, ("Vertrags_Nr",))
        self.assertEqual(sepa.roles["kontoinhaber"].default_from, ("konto", "inhaber"))
        self.assertEqual(sepa.signer, "kontoinhaber")
        self.assertEqual(len(sepa.values["Bank_Kontoinhaber"].candidates), 3)

    def test_recognised_by_field_names(self):
        self.write("test", GOOD)
        templates = FormTemplates(self.folder)
        self.assertEqual([t.name for t in templates.matching({"Name", "Datum", "Herr", "Mehr"})], ["test"])
        self.assertEqual(templates.matching({"Name", "Datum"}), [])
        self.assertIsNone(templates.choose(None, {"Name"}))
        with self.assertRaises(FormError) as caught:
            templates.choose("test", {"Name"})
        self.assertIn("Datum", str(caught.exception))
        self.write("zweite", GOOD)
        with self.assertRaises(FormError):
            templates.choose(None, {"Name", "Datum", "Herr"})

    def test_faults_name_file_and_entry(self):
        cases = {
            "unbekannte Rolle": GOOD.replace("{person.nachname}", "{konto.iban}"),
            "falsches Feld": GOOD.replace("{person.nachname}", "{person.iban}"),
            "falsches Format": GOOD.replace("{heute:tt.mm.jjjj}", "{heute:gruppen}"),
            "unbekannter Schlüssel": GOOD.replace('titel = "Test"', 'titel = "Test"\nfarbe = "rot"'),
            "Klammer": GOOD.replace('"{person.nachname}"', '"{person.nachname"'),
            "Art": GOOD.replace('art = "person"', 'art = "hund"'),
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.write("kaputt", text)
                with self.assertRaises(FormError) as caught:
                    FormTemplates(self.folder).get("kaputt")
                self.assertIn("kaputt.toml", str(caught.exception))

    def test_expressions(self):
        parts = ValueExpression("D-{person.plz} {{x}}").parts
        self.assertEqual(parts[0], "D-")
        self.assertEqual(parts[-1], " {x}")
        self.assertIsNone(ValueExpression("D-{person.plz}").render(lambda ref: ""), "an empty placeholder: no value")
        self.assertEqual(ValueExpression("{heute:ttmmjjjj}").render(lambda ref: "08122026"), "08122026")


if __name__ == "__main__":
    unittest.main()
