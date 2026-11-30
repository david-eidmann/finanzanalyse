"""The stored original of a mail conversation: render -> parse gives the same mails for every body (also
bodies that look like the format itself), the same mails render the same bytes, and anything that is not
exactly the format is refused with the reason. Invented mails."""
import unittest
from datetime import datetime, timedelta, timezone

from finanzanalyse.documents.mailtext.conversation_attachment import ConversationAttachment
from finanzanalyse.documents.mailtext.conversation_file import ConversationFile
from finanzanalyse.documents.mailtext.conversation_mail import ConversationMail
from finanzanalyse.documents.transcription.errors import UnreadableDocumentError

from .conversation_samples import CONVERSATIONS, OFFER, attachment, mail

NASTY_BODIES = {
    "empty": "",
    "only a line end": "\n",
    "trailing blank lines": "Text\n\n\n",
    "leading blank lines": "\n\nText",
    "crlf": "eins\r\nzwei\r\n",
    "cr": "eins\rzwei\r",
    "looks like the format": ("Mail-Schriftwechsel, Format 1\nMails: 9\n\nMessage-ID: x@y\nDatum: unbekannt\n"
                              "Von: a\nBetreff: b\nRichtung: gesendet\nZeilen: 99\n\nZeilen: 0\n"),
    "unicode line separators": "eins zwei drei\x0bvier\x0cfünf\x85sechs",
    "blanks and tabs": "  eingerückt\n\tTab am Anfang\nLeerzeichen am Ende   \n \n",
    "markers": "<!-- Seite 1 -->\n+++\n# Überschrift\n---\n\\Backslash",
}


class RoundTripTest(unittest.TestCase):
    def test_every_nasty_body_comes_back_unchanged(self):
        for name, body in NASTY_BODIES.items():
            with self.subTest(body=name):
                mails = (mail(OFFER, 3), mail(body, 4, own=True), mail(body, 5))
                self.assertEqual(ConversationFile.parse(ConversationFile.render(mails)), mails)

    def test_line_ends_are_normalised_on_construction(self):
        self.assertEqual(mail("eins\r\nzwei\rdrei").body, "eins\nzwei\ndrei")
        self.assertNotIn(b"\r", ConversationFile.render([mail("eins\r\nzwei\r")]))

    def test_header_values_are_folded_to_one_line(self):
        m = ConversationMail(" <id@x> ", None, "Erika\r\nBeispiel  <e@x.example>", ("a@x.example\n", "", " "),
                             "Betreff mit\nZeilenumbruch und mehr", False,
                             (ConversationAttachment("Datei\nname.pdf", "Application/PDF; name=\"x\"", 7),), "Text")
        self.assertEqual((m.message_id, m.sender, m.recipients, m.subject),
                         ("<id@x>", "Erika Beispiel <e@x.example>", ("a@x.example",), "Betreff mit Zeilenumbruch und mehr"))
        self.assertEqual((m.attachments[0].name, m.attachments[0].content_type), ("Datei name.pdf", "application/pdf"))
        self.assertEqual(ConversationFile.parse(ConversationFile.render([m])), (m,))

    def test_dates_attachments_and_directions(self):
        aware = datetime(2025, 11, 3, 14, 2, 5, 123, tzinfo=timezone(timedelta(hours=1)))
        mails = (mail("a", 1, date=aware),
                 ConversationMail("", None, "", (), "", True, (ConversationAttachment("", "", 0),
                                                              ConversationAttachment("x (pdf, 3 Bytes).pdf", "kaputt", 9),
                                                              attachment("Vertrag (Entwurf).pdf")), "b"))
        data = ConversationFile.render(mails)
        self.assertIn(b"Datum: unbekannt\n", data)
        self.assertIn(b"Anhang: x (pdf, 3 Bytes).pdf (unbekannt, 9 Bytes)\n", data)
        self.assertEqual(ConversationFile.parse(data), mails)

    def test_every_sample_conversation_round_trips(self):
        for name, build in CONVERSATIONS.items():
            with self.subTest(conversation=name):
                mails = tuple(build())
                self.assertEqual(ConversationFile.parse(ConversationFile.render(mails)), mails)

    def test_lone_surrogate_becomes_a_replacement_character(self):
        broken = b"Hallo +2AA- Welt".decode("utf-7")                  # U+D800 alone
        m = mail(broken, 1, subject="Betreff " + broken)
        self.assertEqual((m.body, m.subject), ("Hallo � Welt", "Betreff Hallo � Welt"))
        self.assertEqual(ConversationFile.parse(ConversationFile.render([m])), (m,))

    def test_deterministic(self):
        first = ConversationFile.render(CONVERSATIONS["top_posted"]())
        self.assertEqual(ConversationFile.render(CONVERSATIONS["top_posted"]()), first)
        text = first.decode("utf-8")
        self.assertTrue(text.startswith("Mail-Schriftwechsel, Format 1\nMails: 4\n\nMessage-ID: m3@beispielwerke"))
        self.assertTrue(text.endswith("\n"))

    def test_render_needs_a_mail(self):
        with self.assertRaises(ValueError):
            ConversationFile.render([])


class RefusalTest(unittest.TestCase):
    def setUp(self):
        self.good = ConversationFile.render([mail(OFFER, 3, attachments=[attachment()]), mail("Danke.\n", 4, own=True)])

    def refused(self, data: bytes) -> str:
        with self.assertRaises(UnreadableDocumentError) as cm:
            ConversationFile.parse(data)
        return str(cm.exception)

    def test_garbage_and_foreign_files(self):
        for data in (b"", b"\x00\x01\x02PK\x03\x04", "Hallo Welt\n".encode(), b"\xef\xbb\xbf" + self.good,
                     self.good.replace(b"\n", b"\r\n"), b"\xff\xfe" + self.good, self.good[:20] + b"\xff" + self.good[21:]):
            with self.subTest(data=data[:12]):
                self.refused(data)

    def test_truncated_or_extended(self):
        for cut in (len(self.good) - 1, len(self.good) - 8, self.good.index(b"Zeilen:"), 40):
            with self.subTest(cut=cut):
                self.refused(self.good[:cut])
        self.assertIn("nach der letzten", self.refused(self.good + b"noch eine Zeile\n"))

    def test_changed_by_hand(self):
        cases = {b"Mails: 2": b"Mails: 3", b"Richtung: gesendet": b"Richtung: raus", b"Mails: 2\n": b"Mails: 0\n",
                 b"Von: Gunnar": b"Von:  Gunnar", b"Datum: 2025-11-04": b"Datum: 04.11.2025 ",
                 b"(application/pdf, 4321 Bytes)": b"(application/pdf, viele Bytes)", b"Zeilen: 2\n": b"Zeilen: 02\n",
                 b"An: Erika": b"An:  Erika", b"Betreff: Angebot": b"Betreff:  Angebot"}
        for old, new in cases.items():
            with self.subTest(change=new):
                self.assertIn(old, self.good)
                message = self.refused(self.good.replace(old, new, 1))
                self.assertFalse(message.startswith("Mail-Schriftwechsel"), "the reader puts the file name in front")

    def test_reason_names_the_line(self):
        self.assertIn("Zeile 9", self.refused(self.good.replace(b"Richtung: empfangen", b"Richtung: weg", 1)))
        self.assertIn("erste Zeile", self.refused(b"Mail-Schriftwechsel, Format 2\n"))


if __name__ == "__main__":
    unittest.main()
