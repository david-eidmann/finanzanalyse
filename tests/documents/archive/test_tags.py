import unittest
from collections import Counter

from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.documents.archive.tag_catalog import TagCatalog
from finanzanalyse.documents.archive.tag_catalog_error import TagCatalogError
from finanzanalyse.documents.archive.tag_error import TagError
from finanzanalyse.documents.archive.tag_key import TagKey


def catalog(*entries) -> TagCatalog:
    return TagCatalog.from_data({"tag": [dict(e) for e in entries]})


class TagKeyTest(unittest.TestCase):
    def test_spellings_share_one_key(self):
        for text in ("Gärtnerei", "gaertnerei", "gärtnerei", " GÄRTNEREI ", "Gärtnerei"):
            self.assertEqual(TagKey.of(text), "gaertnerei", text)
        self.assertEqual(TagKey.of("Steuer_Erklärung 2026"), "steuer-erklaerung-2026")
        self.assertEqual(TagKey.of("Café"), "cafe")
        self.assertEqual(TagKey.of("Straße"), "strasse")
        self.assertEqual(TagKey.of("ﬁnanzen"), "finanzen")   # NFKC ligature

    def test_empty_is_an_error(self):
        for text in ("", "  ", "--", "!!"):
            with self.assertRaises(TagError):
                TagKey.of(text)


class TagCatalogTest(unittest.TestCase):
    def test_seed_file_loads(self):
        c = TagCatalog.from_file(DataDir.repo_root() / "regeln" / "tags.toml")
        for name in ("gärtnerei", "amtliches", "finanzen", "rechnung", "bezahlt", "ausstehend", "grundstueck",
                     "haus", "steuererklärung", "steuern", "finanzamt", "privat", "kfz", "coramaps", "arbeit",
                     "deadline", "mahnung", "verein", "versicherung", "kfw", "grundsteuer", "abwasser", "vertrag",
                     "police", "bedingungen", "angebot", "antrag", "kündigung", "wichtig", "erledigt"):
            self.assertTrue(c.known(name), name)
            self.assertTrue(c.get(name).beschreibung)
        self.assertEqual(c.expand("Arbeit"), {"arbeit", "gaertnerei", "coramaps"})
        self.assertEqual(c.narrower("arbeit"), ["gärtnerei", "coramaps"])
        self.assertEqual(c.expand("steuern"), {"steuern", "steuererklaerung", "grundsteuer"})
        self.assertIn("finanzamt", c.related("steuern"))
        self.assertIn("steuern", c.related("finanzamt"), "verwandt works in both directions")
        self.assertEqual(c.display("Gaertnerei"), "gärtnerei")
        self.assertEqual(len(c.descriptions()), len(c))

    def test_display_form(self):
        c = catalog({"name": "Gärtnerei", "beschreibung": "x"})
        self.assertEqual(c.display("gaertnerei"), "Gärtnerei")
        used = {"hofladen": Counter({"Hofladen": 2, "hofladen": 2, "HOFLADEN": 1})}
        self.assertEqual(c.display("Hof_laden", {"hof-laden": Counter({"Hof Laden": 1})}), "Hof Laden")
        self.assertEqual(c.display("hofladen", used), "Hofladen", "tie: sorted first")
        self.assertEqual(c.display("  Neues Wort "), "neues wort")

    def test_umfasst_is_transitive_and_cycles_fail(self):
        c = catalog({"name": "a", "beschreibung": "x", "umfasst": ["b"]},
                    {"name": "b", "beschreibung": "x", "umfasst": ["c"]}, {"name": "c", "beschreibung": "x"})
        self.assertEqual(c.expand("a"), {"a", "b", "c"})
        self.assertEqual(c.expand("unbekannt"), {"unbekannt"})
        with self.assertRaisesRegex(TagCatalogError, "Kreis"):
            catalog({"name": "a", "beschreibung": "x", "umfasst": ["b"]},
                    {"name": "b", "beschreibung": "x", "umfasst": ["a"]})

    def test_strict_reading(self):
        bad = [
            [{"name": "a", "beschreibung": "x", "farbe": "rot"}],
            [{"name": "a"}],
            [{"name": "Gärtnerei", "beschreibung": "x"}, {"name": "gaertnerei", "beschreibung": "y"}],
            [{"name": "a", "beschreibung": "x", "verwandt": ["fehlt"]}],
            [{"name": "a", "beschreibung": "x", "umfasst": ["a"]}],
            [{"name": "a", "beschreibung": "x", "umfasst": "b"}],
        ]
        for entries in bad:
            with self.subTest(entries=entries), self.assertRaises(TagCatalogError):
                catalog(*entries)
        with self.assertRaises(TagCatalogError):
            TagCatalog.from_data({"tags": []})


if __name__ == "__main__":
    unittest.main()
