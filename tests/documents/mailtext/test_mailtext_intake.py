"""A .mailtext file through the ordinary intake: stored unchanged, ONE header-only request with the
reading text, and that text is the stored transcript; with --lokal no request at all. Invented mails,
fake transcriber, no network."""
from documents.intake.intake_case import IntakeCase
from documents.mailtext.conversation_samples import CONVERSATIONS
from finanzanalyse.documents.mailtext.conversation_file import ConversationFile
from finanzanalyse.documents.mailtext.conversation_text import ConversationText


class MailtextIntakeTest(IntakeCase):
    def test_drop_zone_mailtext_one_header_call_and_the_reading_text_as_transcript(self):
        mails = CONVERSATIONS["top_posted"]()
        data = ConversationFile.render(mails)
        self.drop("Schriftwechsel Angebot.mailtext", data)
        self.run_ok("dokumente", "intake")
        self.assertEqual(self.api_names(), ["Schriftwechsel Angebot.mailtext"])
        request = self.api.requests[0]
        expected = ConversationText(mails).extracted()
        self.assertEqual(request.extracted, expected, "header-only: the reading text, never the bytes")
        doc = self.store.find(self.sha(data))
        self.assertIsNotNone(doc)
        self.assertEqual(doc.original_path.read_bytes(), data)
        self.assertEqual(doc.original_path.suffix, ".mailtext")
        self.assertTrue(doc.text.endswith(expected.text), "the stored transcript is the reading text")
        self.assertIn("Wiederholter Text ausgelassen", doc.text)

    def test_lokal_without_any_request(self):
        data = ConversationFile.render(CONVERSATIONS["forwarded"]())
        self.drop("Schriftwechsel Nebenkosten.mailtext", data, local=True)
        self.run_ok("dokumente", "intake")
        self.assertEqual(self.api.requests, [])
        doc = self.store.find(self.sha(data))
        self.assertTrue(doc.header.nur_lokal)
        self.assertIn("Die Nachzahlung von 56,78 Euro", doc.text)
