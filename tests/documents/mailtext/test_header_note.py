"""The header-only call on a mail conversation: the same request shape as for every locally read file
(one text block, the same cached system text, the same schema), only the note in the user text is the
one for mail conversations; every other type keeps EXTRACTION_NOTE word for word. A long conversation is
shown by its END (the newest mails carry the state). Fake SDK, no network."""
from datetime import date, datetime, timedelta

from documents.mailtext.conversation_samples import CONVERSATIONS, mail
from documents.transcription.fake_sdk_client import FakeSdkClient, answer, message
from papierkram.documents.mailtext.conversation_file import ConversationFile
from papierkram.documents.mailtext.conversation_text import ConversationText
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser
from papierkram.documents.transcription import header_prompt
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.document_media_type import DocumentMediaType
from papierkram.documents.transcription.header_prompt import HeaderPrompt
from papierkram.documents.transcription.ranged_transcriber import RangedTranscriber
from papierkram.documents.transcription.transcription_request import TranscriptionRequest
from support.scratch_dirs import TempDirTestCase

TAGS = (("rechnung", "jede Rechnung"),)


class HeaderNoteTest(TempDirTestCase):
    @staticmethod
    def masked(text: str) -> str:
        """the text as the pseudonymised call sends it (patterns only: no term list in a test; the mail
        addresses of the samples are the first finds of the call, so the numbering is the same)"""
        return Pseudonymiser().session("test").mask(text)

    def call(self, name: str, data: bytes, extracted) -> dict:
        path = self.tmp / name
        path.write_bytes(data)
        body = answer()
        del body["transkript"]
        client = FakeSdkClient(message(body))
        RangedTranscriber(ClaudeTranscriber(client, "claude-sonnet-5-5"), max_tokens=64_000).transcribe(
            TranscriptionRequest(path, DocumentMediaType.of(path), date(2026, 11, 30), known_tags=TAGS,
                                 extracted=extracted))
        self.assertEqual(len(client.calls), 1)
        return client.calls[0]

    def test_mail_note_in_the_user_text_only(self):
        mails = CONVERSATIONS["top_posted"]()
        extracted = ConversationText(mails).extracted()
        mail_call = self.call("Schriftwechsel.mailtext", ConversationFile.render(mails), extracted)
        xlsx_call = self.call("tabelle.xlsx", b"PK\x03\x04", extracted)
        self.assertEqual(sorted(mail_call), sorted(xlsx_call), "the same request shape")
        for key in ("system", "output_config", "max_tokens", "model"):
            self.assertEqual(mail_call[key], xlsx_call[key], key)
        user = mail_call["messages"][0]["content"]
        self.assertEqual([b["type"] for b in user], ["text"])
        text = user[0]["text"]
        self.assertIn("Schriftwechsel.mailtext (Mail-Schriftwechsel)", text)
        self.assertIn(header_prompt.MAIL_CONVERSATION_NOTE, text)
        self.assertNotIn(header_prompt.EXTRACTION_NOTE, text)
        self.assertIn(ConversationText.OWN_LINE, header_prompt.MAIL_CONVERSATION_NOTE)
        self.assertTrue(text.endswith(self.masked(extracted.text).rstrip("\n")))
        self.assertIn(header_prompt.EXTRACTION_NOTE, xlsx_call["messages"][0]["content"][0]["text"])

    def test_extraction_note_unchanged_and_version(self):
        self.assertEqual(header_prompt.EXTRACTION_NOTE,
                         "Den folgenden Text hat ein Programm auf Gunnars Rechner aus dieser Datei ausgelesen. "
                         "Zahlen aus Tabellen sind Rohwerte mit Dezimalpunkt (1234.5 bedeutet 1.234,50), Daten "
                         "stehen als JJJJ-MM-TT, die Zeilen `<!-- Blatt N: Name -->` und `<!-- Folie N -->` "
                         "markieren Tabellenblätter und Folien. Schreib nichts ab, fülle nur die Felder.")
        self.assertEqual(HeaderPrompt.VERSION, 103)

    def test_long_conversation_header_sees_the_newest_mails(self):
        mails = []
        for n in range(1, 31):
            body = "\n".join(f"Mail {n} Zeile {i}: erfundener Text zum Vorgang {n * 1000 + i}" for i in range(50))
            mails.append(mail(body + ("\nLETZTER STAND: Bitte zahlen Sie 99,00 Euro bis 15.01.2027." if n == 30 else ""),
                              n, date=datetime(2026, 1, 1) + timedelta(days=n)))
        extracted = ConversationText(mails).extracted()
        self.assertTrue(extracted.newest_last)
        call = self.call("Schriftwechsel.mailtext", ConversationFile.render(mails), extracted)
        text = call["messages"][0]["content"][0]["text"]
        sent = HeaderPrompt.sent_chars(extracted)
        self.assertLessEqual(sent, HeaderPrompt.HEADER_TEXT_CHARS)
        self.assertIn("## Mail 30 von 30", text)
        self.assertTrue(text.endswith("LETZTER STAND: Bitte zahlen Sie 99,00 Euro bis 15.01.2027."))
        self.assertNotIn("## Mail 1 von 30", text)
        shown = HeaderPrompt.shown_of(extracted)
        self.assertTrue(shown.startswith("## Mail "), "cut at a mail heading")
        cut = (f"[… gekürzt: die letzten {sent:,} von {extracted.total_chars:,} Zeichen]").replace(",", ".")
        self.assertIn(cut + "\n\n" + self.masked(shown).rstrip("\n"), text)
        self.assertIn(f"aus den letzten {sent:,} von".replace(",", "."), HeaderPrompt.notes(extracted)[-1])
