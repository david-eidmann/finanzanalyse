"""TomlWriter strings (every character TOML needs escaped, surrogates refused), TomlComments and the
German TextFolding - the shared text helpers of core."""
import tomllib
import unittest

from finanzanalyse.core.errors import FinanzError, TomlValueError
from finanzanalyse.core.text_folding import TextFolding
from finanzanalyse.core.toml_comments import TomlComments
from finanzanalyse.core.toml_writer import TomlWriter


class TomlWriterStringTest(unittest.TestCase):
    def test_every_ascii_and_some_unicode_round_trips(self):
        text = "".join(chr(c) for c in range(0x80)) + "\u0085 äöüß € \U0001F600 \u2028"
        written = TomlWriter.value(text)
        self.assertEqual(tomllib.loads(f"k = {written}")["k"], text)
        self.assertIn("\\u007f", written, "DEL is forbidden raw in TOML")

    def test_key_with_control_character_round_trips(self):
        line = f"{TomlWriter.key('a b\x7f')} = 1"
        self.assertEqual(tomllib.loads(line), {"a b\x7f": 1})

    def test_lone_surrogate_is_a_named_error(self):
        with self.assertRaises(TomlValueError) as cm:
            TomlWriter.value("Titel \ud800 Ende")
        self.assertIn("Stelle 7", str(cm.exception))
        self.assertIsInstance(cm.exception, FinanzError)


class TomlCommentsTest(unittest.TestCase):
    def test_comments_outside_strings_only(self):
        text = ('# oben\n'
                'a = "x # kein Kommentar \\" # auch keiner"  # hinter a\n'
                "b = 'c:\\pfad # nein'\n"
                'c = """mehr\n# keiner\nzeilig"""" # nach c\n'
                "d = '''# nein'''\n"
                "[t]   # Tabelle\n")
        tomllib.loads(text)
        self.assertEqual(TomlComments.of(text), ("# oben", "# hinter a", "# nach c", "# Tabelle"))


class TextFoldingTest(unittest.TestCase):
    def test_german_spellings_fold_together(self):
        for a, b in (("Müller", "Mueller"), ("Straße", "Strasse"), ("Gärtnerei", "Gaertnerei"), ("Café", "Cafe"),
                     ("ÖKO", "OeKO"), ("Ærø", "Aeroe"), ("Łódź", "Lodz")):
            self.assertEqual(TextFolding.fold(a), b)
        self.assertEqual(TextFolding.key("Müller STRASSE Straße"), "mueller strasse strasse")


if __name__ == "__main__":
    unittest.main()
