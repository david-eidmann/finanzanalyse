"""Units of Gunnar's private name list: NamePattern (whole words, folding, * ?), PrivateNames (certain vs.
ambiguous, file names), NameExcerpts (lines around a hit, capped), NamePrompt.parse and NameVerdictStore
(remembered per content and list). Invented names only."""
import unittest
from decimal import Decimal

from finanzanalyse.core.text_folding import TextFolding
from finanzanalyse.documents.mailsource.mail_source_error import MailSourceError
from finanzanalyse.documents.mailsource.name_verdict_store import NameVerdictStore
from finanzanalyse.documents.name_excerpts import NameExcerpts
from finanzanalyse.documents.name_pattern import NamePattern
from finanzanalyse.documents.private_names import PrivateNames
from finanzanalyse.documents.documents_error import DocumentsError
from finanzanalyse.documents.transcription.name_prompt import NamePrompt
from support.scratch_dirs import TempDirTestCase


def hits(pattern: str, text: str) -> bool:
    return NamePattern.of(pattern, PrivateNames.SETTINGS).hits(TextFolding.key(text))


class NamePatternTest(unittest.TestCase):
    def test_whole_words_only(self):
        self.assertTrue(hits("Tom", "Hallo Tom, wie geht's?"))
        self.assertTrue(hits("Tom", "tom_beispiel@example.de"))
        for text in ("Atomstrom 2026", "Tomate", "Phantom"):
            self.assertFalse(hits("Tom", text), text)

    def test_umlauts_and_sharp_s_fold(self):
        self.assertTrue(hits("Jürgen", "Juergen Beispiel"))
        self.assertTrue(hits("Juergen", "JÜRGEN"))
        self.assertTrue(hits("Strauß", "Familie Strauss"))
        self.assertTrue(hits("Tom Müller", "tom.mueller@example.de"))
        self.assertFalse(hits("Tom Müller", "Müller Tom"))

    def test_wildcards(self):
        self.assertTrue(hits("Til*", "Tilda"))
        self.assertTrue(hits("Til*", "Til"))
        self.assertFalse(hits("Til*", "Mantil"))
        self.assertTrue(hits("Til?a", "Tilda"))
        self.assertFalse(hits("Til?a", "Tila"))

    def test_a_pattern_of_wildcards_only_is_refused(self):
        with self.assertRaises(DocumentsError):
            NamePattern.of("*", PrivateNames.SETTINGS)


class PrivateNamesTest(unittest.TestCase):
    def setUp(self):
        self.names = PrivateNames(["Tilda"], family_name="Beispielmann")

    def test_first_name_next_to_the_family_name_is_certain(self):
        for text in ("Patientin: Tilda Beispielmann", "Beispielmann, Tilda", "an tilda.beispielmann@example.de",
                     "Tilda\nBeispielmann"):
            finding = self.names.find([text])
            self.assertTrue(finding is not None and finding.certain, text)
            self.assertEqual(finding.excerpts, (), "a certain hit needs no excerpt")

    def test_a_bare_first_name_is_ambiguous_with_excerpts(self):
        finding = self.names.find(["Guten Tag,", "Ihre Ansprechpartnerin Tilda Muster hilft gern."])
        self.assertFalse(finding.certain)
        self.assertEqual(finding.first_names, ("Tilda",))
        self.assertEqual(finding.excerpts, ("Ihre Ansprechpartnerin Tilda Muster hilft gern.",))

    def test_no_name_no_finding(self):
        self.assertIsNone(self.names.find(["Atomstrom-Abrechnung", "Beispielmann allein"]))
        self.assertIsNone(PrivateNames().find(["Tilda"]))

    def test_pattern_with_the_family_name_itself_is_certain(self):
        names = PrivateNames(["Tilda Beispielmann"], family_name="Beispielmann")
        self.assertTrue(names.find(["Betrifft Tilda Beispielmann"]).certain)

    def test_file_name_hit(self):
        for name in ("Tilda_Zeugnis.pdf", "zeugnis-tilda-2024.pdf", "2024Tilda03.pdf", "scan.Tilda.pdf",
                     "ordner/TILDA 1.jpg"):
            self.assertIsNotNone(self.names.file_name_hit(name), name)
        for name in ("Mathilda.pdf", "Tildas_Ding.pdf", "Rechnung.pdf"):
            self.assertIsNone(self.names.file_name_hit(name), name)
        self.assertIsNotNone(self.names.file_name_hit("rechnung.pdf", "tilda.zip"), "the archive's name counts too")

    def test_signature_changes_with_the_list(self):
        self.assertNotEqual(self.names.signature, PrivateNames(["Tilda", "Emil"], family_name="Beispielmann").signature)
        self.assertEqual(self.names.signature, PrivateNames(["tilda"], family_name="beispielmann").signature)

    def test_settings_are_checked(self):
        self.assertEqual(PrivateNames.settings({}), ((), ""))
        for section in ({"nur_lokal": "Tilda"}, {"nur_lokal": [""]}, {"familienname": 3}, {"andere": 1}):
            with self.assertRaises(DocumentsError, msg=section):
                PrivateNames.settings(section)


class NameExcerptsTest(unittest.TestCase):
    def test_neighbours_dedup_and_caps(self):
        pattern = NamePattern.of("Tilda", PrivateNames.SETTINGS)
        text = "vorher\nTilda kommt\nnachher\nweit weg"
        self.assertEqual(NameExcerpts.of([text, text], [pattern]), ("vorher\nTilda kommt\nnachher",))
        long_line = "x " * 400 + "Tilda" + " y" * 400
        [cut] = NameExcerpts.of([long_line], [pattern])
        self.assertLessEqual(len(cut), NameExcerpts.MAX_CHARS)
        self.assertIn("Tilda", cut)
        many = "\n\n".join(f"Zeile {i} Tilda" for i in range(20))
        self.assertEqual(len(NameExcerpts.of([many], [pattern])), NameExcerpts.MAX_EXCERPTS)


class NamePromptTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(NamePrompt.parse('{"einordnung": "familie", "vorname": "Tilda"}'), ("familie", "Tilda"))
        for answer in ('{"einordnung": "vielleicht", "vorname": ""}', "[]", "kein json"):
            with self.assertRaises(ValueError, msg=answer):
                NamePrompt.parse(answer)


class NameVerdictStoreTest(TempDirTestCase):
    def test_remembered_per_content_and_list(self):
        store = NameVerdictStore(self.tmp)
        key = NameVerdictStore.key(b"gespraech", "liste")
        self.assertIsNone(store.get(key))
        store.put(key, "nicht_familie", "Tilda", Decimal("0.0021"))
        again = NameVerdictStore(self.tmp)
        self.assertEqual(again.get(key), ("nicht_familie", "Tilda"))
        self.assertEqual(again.total_usd(), Decimal("0.0021"))
        self.assertIsNone(again.get(NameVerdictStore.key(b"gespraech mehr", "liste")))
        self.assertIsNone(again.get(NameVerdictStore.key(b"gespraech", "andere liste")))

    def test_unreadable_file_fails_closed(self):
        (self.tmp / NameVerdictStore.FILE_NAME).write_text("{kaputt", encoding="utf-8")
        with self.assertRaises(MailSourceError):
            NameVerdictStore(self.tmp).get("x")
