"""ClassificationRules: the committed regeln/einstufung.toml loads; the strict reader on small invented data;
estimate(), title(), pairs(), guide()."""
import copy
import unittest

from papierkram.core.data_dir import DataDir
from papierkram.documents.classification.classification import Classification
from papierkram.documents.classification.classification_error import ClassificationError
from papierkram.documents.classification.classification_rules import ClassificationRules

DATA = {
    "wichtigkeit": {"regel": "Je schlimmer der Verlust, desto höher."},
    "kategorie": [
        {"name": "steuer", "titel": "Steuer", "beschreibung": "Finanzamt",
         "unter": [{"name": "lohnsteuer", "titel": "Lohnsteuer", "beschreibung": "Bescheinigung"},
                   {"name": "sonstiges", "titel": "Sonstige"}]},
        {"name": "wohnen", "titel": "Wohnen", "unter": [{"name": "miete", "titel": "Miete"}, {"name": "sonstiges"}]},
        {"name": "sonstiges", "titel": "Sonstiges", "unter": [{"name": "unklar", "titel": "Unklar"},
                                                              {"name": "sonstiges"}]},
    ],
    "schaetzung": [
        {"tags": ["Steuer"], "wichtigkeit": 8, "kategorie": "steuer/lohnsteuer"},
        {"absender": ["Finanzamt"], "wichtigkeit": 6},
        {"titel": ["Mietvertrag"], "kategorie": "wohnen/miete"},
        {"titel": ["Werbung"], "wichtigkeit": 1, "kategorie": "sonstiges/sonstiges"},
    ],
    "schaetzung_standard": {"wichtigkeit": 4, "kategorie": "sonstiges/unklar"},
}


def rules(**changes) -> ClassificationRules:
    data = copy.deepcopy(DATA)
    data.update(changes)
    return ClassificationRules.from_data(data)


class CommittedFileTest(unittest.TestCase):
    def test_the_committed_file_loads(self):
        loaded = ClassificationRules.from_file(DataDir.repo_root() / "regeln" / ClassificationRules.FILE_NAME)
        self.assertGreater(len(loaded.categories), 3)
        self.assertIn("sonstiges/unklar", loaded.pairs())
        for category in loaded.categories:
            self.assertIsNotNone(category.sub("sonstiges"), category.key)
        self.assertTrue(loaded.known(loaded.default.kategorie, loaded.default.unterkategorie))
        self.assertIn(loaded.rubric, loaded.guide())
        low, high = ClassificationRules.IMPORTANCE
        self.assertTrue(low <= loaded.default.wichtigkeit <= high)

    def test_missing_file_is_an_error(self):
        with self.assertRaises(ClassificationError):
            ClassificationRules.from_file(DataDir.repo_root() / "regeln" / "gibtsnicht.toml")


class StrictReaderTest(unittest.TestCase):
    def refused(self, needle: str, **changes):
        with self.assertRaises(ClassificationError) as caught:
            rules(**changes)
        self.assertIn(needle, str(caught.exception))

    def test_valid_data_loads(self):
        loaded = rules()
        self.assertEqual(loaded.default, Classification(4, "sonstiges", "unklar"))
        self.assertEqual(len(loaded.rules), 4)

    def test_unknown_top_key(self):
        self.refused("farbe", farbe={})

    def test_missing_section(self):
        data = copy.deepcopy(DATA)
        del data["schaetzung_standard"]
        with self.assertRaises(ClassificationError) as caught:
            ClassificationRules.from_data(data)
        self.assertIn("schaetzung_standard", str(caught.exception))

    def test_unknown_key_in_a_category(self):
        data = copy.deepcopy(DATA)
        data["kategorie"][0]["farbe"] = "rot"
        self.refused("farbe", kategorie=data["kategorie"])

    def test_category_without_sonstiges_sub(self):
        data = copy.deepcopy(DATA)
        data["kategorie"][1]["unter"] = [{"name": "miete"}]
        self.refused("sonstiges", kategorie=data["kategorie"])

    def test_missing_unclear_pair(self):
        data = copy.deepcopy(DATA)
        data["kategorie"][2]["unter"] = [{"name": "sonstiges"}]
        self.refused("unklar", kategorie=data["kategorie"])

    def test_bad_key_and_duplicates(self):
        data = copy.deepcopy(DATA)
        data["kategorie"][0]["name"] = "Steuer!"
        self.refused("name", kategorie=data["kategorie"])
        data = copy.deepcopy(DATA)
        data["kategorie"].append(copy.deepcopy(data["kategorie"][0]))
        self.refused("doppelt", kategorie=data["kategorie"])

    def test_rule_with_unknown_category(self):
        self.refused("kategorie", schaetzung=[{"tags": ["x"], "kategorie": "steuer/gibtsnicht"}])
        self.refused("kategorie", schaetzung=[{"tags": ["x"], "kategorie": "nix/sonstiges"}])
        self.refused("kategorie", schaetzung=[{"tags": ["x"], "kategorie": "steuer"}])

    def test_rule_importance_out_of_range(self):
        for value in (0, 11, "8", 7.5, True):
            with self.subTest(value=value):
                self.refused("wichtigkeit", schaetzung=[{"tags": ["x"], "wichtigkeit": value}])

    def test_rule_needs_a_criterion_and_an_effect(self):
        self.refused("Angabe", schaetzung=[{"wichtigkeit": 5}])
        self.refused("setzt nichts", schaetzung=[{"tags": ["x"]}])

    def test_rule_unknown_key(self):
        self.refused("farbe", schaetzung=[{"tags": ["x"], "wichtigkeit": 5, "farbe": 1}])

    def test_default_needs_both_values(self):
        self.refused("schaetzung_standard", schaetzung_standard={"wichtigkeit": 4})

    def test_rubric_must_be_text(self):
        self.refused("regel", wichtigkeit={"regel": "  "})
        self.refused("regel", wichtigkeit={"regel": "x", "mehr": "y"})


class EstimateTest(unittest.TestCase):
    def setUp(self):
        self.rules = rules()

    def test_first_rule_per_field_wins(self):
        value = self.rules.estimate(["steuer"], "Finanzamt Beispiel", "Bescheid")
        self.assertEqual(value, Classification(8, "steuer", "lohnsteuer"))

    def test_fields_come_from_different_rules(self):
        value = self.rules.estimate([], "Finanzamt Beispiel", "Mietvertrag Haus")
        self.assertEqual(value, Classification(6, "wohnen", "miete"))

    def test_tags_and_senders_fold_case_and_umlauts(self):
        value = self.rules.estimate(["STEUER"], "", "")
        self.assertEqual(value.kategorie, "steuer")
        self.assertEqual(self.rules.estimate([], "FINANZAMT", "").wichtigkeit, 6)

    def test_default_when_nothing_matches(self):
        self.assertEqual(self.rules.estimate(["rechnung"], "Beispiel AG", "Brief"), Classification(4, "sonstiges", "unklar"))

    def test_default_fills_the_missing_field_only(self):
        value = self.rules.estimate([], "Finanzamt", "Brief")
        self.assertEqual(value, Classification(6, "sonstiges", "unklar"))

    def test_none_sender_and_title_are_tolerated(self):
        self.assertEqual(self.rules.estimate([], None, None), self.rules.default)


class CatalogueTest(unittest.TestCase):
    def setUp(self):
        self.rules = rules()

    def test_pairs_in_catalogue_order(self):
        self.assertEqual(self.rules.pairs(), ("steuer/lohnsteuer", "steuer/sonstiges", "wohnen/miete",
                                              "wohnen/sonstiges", "sonstiges/unklar", "sonstiges/sonstiges"))

    def test_known(self):
        self.assertTrue(self.rules.known("steuer"))
        self.assertTrue(self.rules.known("steuer", "lohnsteuer"))
        self.assertFalse(self.rules.known("steuer", "miete"))
        self.assertFalse(self.rules.known("nix"))

    def test_title(self):
        self.assertEqual(self.rules.title("steuer"), "Steuer")
        self.assertEqual(self.rules.title("steuer", "lohnsteuer"), "Steuer / Lohnsteuer")
        self.assertEqual(self.rules.title("steuer", "weg"), "Steuer / weg?")
        self.assertEqual(self.rules.title("nix"), "nix?")
        self.assertEqual(self.rules.title(""), "")

    def test_guide_has_rubric_and_every_pair(self):
        guide = self.rules.guide()
        self.assertIn("Je schlimmer der Verlust, desto höher.", guide)
        for pair in self.rules.pairs():
            self.assertIn(f"`{pair}`", guide)
        self.assertIn("sonstiges/unklar", guide)
        self.assertEqual(guide, self.rules.guide(), "same text for every call (cacheable)")
