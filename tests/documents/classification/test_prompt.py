"""ClassificationPrompt: parse of an answer, the excerpt cut at a line end, the schema and the user text."""
import unittest

from papierkram.documents.classification.classification import Classification
from papierkram.documents.classification.classification_prompt import ClassificationPrompt
from papierkram.documents.classification.classification_rules import ClassificationRules
from papierkram.documents.transcription.errors import InvalidTranscriptionResponseError

DATA = {
    "wichtigkeit": {"regel": "Je schlimmer der Verlust, desto höher."},
    "kategorie": [
        {"name": "steuer", "titel": "Steuer", "beschreibung": "Finanzamt",
         "unter": [{"name": "lohnsteuer", "titel": "Lohnsteuer"}, {"name": "sonstiges"}]},
        {"name": "sonstiges", "titel": "Sonstiges", "unter": [{"name": "unklar", "titel": "Unklar"},
                                                              {"name": "sonstiges"}]},
    ],
    "schaetzung": [],
    "schaetzung_standard": {"wichtigkeit": 4, "kategorie": "sonstiges/unklar"},
}
RULES = ClassificationRules.from_data(DATA)


class ParseTest(unittest.TestCase):
    def test_valid_answer(self):
        value = ClassificationPrompt.parse({"wichtigkeit": 8, "kategorie": "steuer/lohnsteuer"}, RULES, "a.pdf")
        self.assertEqual(value, Classification(8, "steuer", "lohnsteuer"))

    def test_bad_answers_are_refused(self):
        for answer in ({"wichtigkeit": 0, "kategorie": "steuer/lohnsteuer"},
                       {"wichtigkeit": 11, "kategorie": "steuer/lohnsteuer"},
                       {"wichtigkeit": "8", "kategorie": "steuer/lohnsteuer"},
                       {"wichtigkeit": 5, "kategorie": "steuer/gibtsnicht"},
                       {"wichtigkeit": 5, "kategorie": "steuer"},
                       {"wichtigkeit": 5, "kategorie": "nix/sonstiges"},
                       {"wichtigkeit": 5, "kategorie": None},
                       {"kategorie": "steuer/lohnsteuer"}, {"wichtigkeit": 5}):
            with self.subTest(answer=answer), self.assertRaises(InvalidTranscriptionResponseError) as caught:
                ClassificationPrompt.parse(answer, RULES, "a.pdf")
            self.assertIn("a.pdf", str(caught.exception))

    def test_answer_reads_json_text(self):
        prompt = ClassificationPrompt(RULES)
        self.assertEqual(prompt.answer('{"wichtigkeit": 2, "kategorie": "sonstiges/unklar"}', "x"),
                         Classification(2, "sonstiges", "unklar"))
        for raw in ("kein json", "[1, 2]"):
            with self.assertRaises(InvalidTranscriptionResponseError):
                prompt.answer(raw, "x")


class ExcerptTest(unittest.TestCase):
    def test_short_text_is_kept_stripped(self):
        self.assertEqual(ClassificationPrompt.excerpt("  kurz\ntext \n"), "kurz\ntext")
        self.assertEqual(ClassificationPrompt.excerpt(""), "")

    def test_long_text_is_cut_at_a_line_end(self):
        line = "x" * 99
        text = "\n".join([line] * 60)                  # about 6,000 characters
        cut = ClassificationPrompt.excerpt(text)
        body, tail = cut.rsplit("\n", 1)
        self.assertEqual(tail, "[… gekürzt]")
        self.assertLessEqual(len(body), ClassificationPrompt.EXCERPT_CHARS)
        self.assertTrue(all(part == line for part in body.split("\n")), "only whole lines")

    def test_long_text_without_line_end_is_cut_hard(self):
        cut = ClassificationPrompt.excerpt("y" * 5000)
        self.assertEqual(cut, "y" * ClassificationPrompt.EXCERPT_CHARS + "\n[… gekürzt]")

    def test_user_text_contains_the_header_and_the_excerpt(self):
        prompt = ClassificationPrompt(RULES)
        text = prompt.user_text(title="Bescheid", sender="Finanzamt Beispiel", date="2026-11-01", tags=["steuer"],
                                summary="Kurz.", text=("a" * 99 + "\n") * 60, file_name="b.pdf")
        for needle in ("Datei: b.pdf", "Titel: Bescheid", "Absender: Finanzamt Beispiel", "Datum: 2026-11-01",
                       "Schlagwörter: steuer", "Zusammenfassung: Kurz.", "[… gekürzt]"):
            self.assertIn(needle, text)
        empty = prompt.user_text(title="", sender="", date="", tags=[], summary="", text="", file_name="c.pdf")
        self.assertIn("(keine Abschrift", empty)
        self.assertIn("Titel: (ohne)", empty)


class SchemaTest(unittest.TestCase):
    def test_schema_is_closed_over_the_catalogue(self):
        schema = ClassificationPrompt(RULES).schema()
        self.assertEqual(schema["properties"]["kategorie"]["enum"], list(RULES.pairs()))
        self.assertEqual(set(schema["required"]), {"wichtigkeit", "kategorie"})
        self.assertFalse(schema["additionalProperties"])

    def test_params_carry_system_text_with_the_rubric_and_the_beta(self):
        prompt = ClassificationPrompt(RULES)
        params = prompt.build_params("modell-x", "Frage", "beta-1")
        self.assertIn("Je schlimmer der Verlust", params["system"][0]["text"])
        self.assertEqual(params["betas"], ["beta-1"])
        self.assertNotIn("betas", prompt.build_params("modell-x", "Frage", None))
        self.assertGreater(ClassificationPrompt.input_tokens(3000), ClassificationPrompt.input_tokens(0))
