"""DraftText: the one normalisation behind every hash and comparison of a draft."""
import unittest

from papierkram.mail.drafts.draft_text import DraftText

TEXT = "Sehr geehrte Damen und Herren,\n\nbitte prüfen Sie meinen Vertrag. Die Police liegt bei.\n\nGrüße\nErika\n"


class DraftTextTest(unittest.TestCase):
    def test_wrapping_flowed_and_crlf_give_the_same_hash(self):
        wrapped = ("Sehr geehrte Damen und Herren,\r\n\r\nbitte prüfen Sie meinen \r\nVertrag. Die Police "
                   "liegt\r\nbei.\r\n\r\nGrüße\r\nErika\r\n")
        self.assertEqual(DraftText.sha256(wrapped), DraftText.sha256(TEXT))

    def test_special_spaces_invisible_marks_and_nfc(self):
        decomposed = "Gru\u0308ße"                     # ü as u + combining diaeresis
        variant = TEXT.replace("Grüße", decomposed).replace("Die Police", "Die\u00a0Police") \
            .replace("Erika", "\ufeff\u2068Erika\u2069\u200b")
        self.assertEqual(DraftText.normalize(variant), DraftText.normalize(TEXT))

    def test_paragraphs_and_blank_lines(self):
        self.assertEqual(DraftText.paragraphs("\n\n  A  b\n c \n \t \nD\n\n\n"), ["A b c", "D"])
        self.assertEqual(DraftText.normalize(TEXT),
                         "Sehr geehrte Damen und Herren,\n\nbitte prüfen Sie meinen Vertrag. Die Police liegt bei."
                         "\n\nGrüße Erika")

    def test_a_changed_word_changes_the_hash(self):
        self.assertNotEqual(DraftText.sha256(TEXT), DraftText.sha256(TEXT.replace("prüfen", "ändern")))

    def test_empty_and_none(self):
        self.assertEqual(DraftText.normalize(" \n\n \u00a0\n"), "")
        self.assertEqual(DraftText.paragraphs(None), [])

    def test_sentences(self):
        self.assertEqual(DraftText.sentences(TEXT),
                         ["Sehr geehrte Damen und Herren,", "bitte prüfen Sie meinen Vertrag.", "Die Police liegt bei.",
                          "Grüße Erika"])
        self.assertEqual(DraftText.sentences("Wirklich? Ja! Gut… Ende"), ["Wirklich?", "Ja!", "Gut…", "Ende"])

    def test_subject_key(self):
        self.assertEqual(DraftText.subject_key("  Vertrag   4711 PRÜFEN "), DraftText.subject_key("vertrag 4711 prüfen"))
        self.assertNotEqual(DraftText.subject_key("Vertrag 4711"), DraftText.subject_key("Vertrag 4712"))
        self.assertEqual(DraftText.subject_key(None), "")


if __name__ == "__main__":
    unittest.main()
