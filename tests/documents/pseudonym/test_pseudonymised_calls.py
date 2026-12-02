"""Every API call that sends only text goes out pseudonymised (ClaudeTranscriber against a fake SDK client):
the header-only call (mail conversation), the transcription of a .txt file and the name classification -
nothing of the term list or the patterns is in the request (system text included), the answer is mapped
back before it is parsed, and the result says how many replacements were made; a PDF call is not touched.
A broken term list sends nothing; an unmappable answer stores nothing and carries the usage. No network,
invented names only."""
import json
from datetime import date

from banking.pdf.statement_pdf_writer import StatementPdfWriter
from documents.transcription.fake_sdk_client import FakeSdkClient, answer, message
from papierkram.documents.localtext.extracted_text import ExtractedText
from papierkram.documents.pseudonym.placeholder import Placeholder as P
from papierkram.documents.pseudonym.pseudonym_answer_error import PseudonymAnswerError
from papierkram.documents.pseudonym.pseudonym_error import PseudonymError
from papierkram.documents.pseudonym.pseudonym_terms import PseudonymTerms
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.document_media_type import DocumentMediaType
from papierkram.documents.transcription.name_question import NameQuestion
from papierkram.documents.transcription.transcription_request import TranscriptionRequest
from support.scratch_dirs import TempDirTestCase

TERMS = PseudonymTerms({P.FIRST_NAME: ("Tilda",), P.FAMILY_NAME: ("Beispielmann",), P.PERSON: ("Gunnar",),
                        P.PLACE: ("Beispielstadt",)})
SECRETS = ("tilda", "beispielmann", "gunnar", "beispielstadt", "de89", "vs-2026-004711", "06151")
CONVERSATION = ("## Mail 1 von 2 - 02.11.2026 10:00\nVon: Beispiel Versicherung <service@versicherung.example>\n"
                "An: Gunnar <gunnar@example.de>\nBetreff: Ihr Vertrag VS-2026-004711\n\n"
                "Sehr geehrter Herr Beispielmann,\nmitversichert ist Tilda ab 01.12.2026, Beitrag 12,34 Euro.\n"
                "IBAN DE89 3704 0044 0532 0130 00\n\n## Mail 2 von 2 - 03.11.2026 09:00\nVon Gunnar gesendet.\n"
                "Danke, Gunnar Beispielmann, Beispielstadt, Tel. 06151 123456\n")


class PseudonymisedCallTest(TempDirTestCase):
    def transcriber(self, outcome, pseudonymiser=None) -> ClaudeTranscriber:
        self.client = FakeSdkClient(outcome)
        return ClaudeTranscriber(self.client, "claude-sonnet-5-5",
                                 pseudonymiser=pseudonymiser or Pseudonymiser(TERMS))

    def sent(self) -> str:
        [params] = self.client.calls
        return json.dumps(params, ensure_ascii=False).casefold()

    def header_request(self) -> TranscriptionRequest:
        path = self.tmp / "Schriftwechsel Ihr Vertrag.mailtext"
        path.write_text(CONVERSATION, encoding="utf-8")
        extracted = ExtractedText(CONVERSATION, newest_last=True)
        return TranscriptionRequest(path, DocumentMediaType.of(path), date(2026, 12, 2), extracted=extracted,
                                    known_tags=(("versicherung", "Policen"),))

    def header_answer(self, **fields) -> dict:
        values = dict(titel="Vertrag [NUMMER-1]: [VORNAME-1] mitversichert", absender="Beispiel Versicherung",
                      zusammenfassung="[PERSON-1] [NACHNAME-1] hat bestätigt.", tags=["versicherung"],
                      referenzen=[{"art": "Vertragsnummer", "wert": "[NUMMER-1]"}])
        body = answer(**{**values, **fields})
        del body["transkript"]
        return body

    def test_header_call_sends_no_term_and_maps_the_answer_back(self):
        result = self.transcriber(message(self.header_answer())).transcribe(self.header_request())
        sent = self.sent()
        for secret in SECRETS:
            self.assertNotIn(secret, sent, secret)
        self.assertIn("[vorname-1]", sent)
        self.assertIn("datenschutz:", sent, "the placeholder note is in the request")
        self.assertIn("12,34 euro", sent, "amounts stay")
        self.assertIn("01.12.2026", sent, "dates stay")
        self.assertEqual(result.titel, "Vertrag VS-2026-004711: Tilda mitversichert")
        self.assertEqual(result.zusammenfassung, "Gunnar Beispielmann hat bestätigt.")
        self.assertEqual(result.referenzen, (("Vertragsnummer", "VS-2026-004711"),))
        self.assertIn("Tilda", result.text, "the stored transcript is the real text")
        self.assertGreater(result.pseudonymised, 10)

    def test_name_classification_is_pseudonymised(self):
        question = NameQuestion(label="Einordnung 1", excerpts=("Ihre Ansprechpartnerin Tilda Becker, Beispielstadt",),
                                subject="Ihr Vertrag", parties=("Beispiel Versicherung",), first_names=("Tilda",),
                                family_name="Beispielmann")
        verdict = self.transcriber(message(json.dumps({"einordnung": "nicht_familie", "vorname": "[VORNAME-1]"}))) \
            .classify_names(question)
        sent = self.sent()
        for secret in ("tilda", "beispielmann", "beispielstadt", "gunnar"):
            self.assertNotIn(secret, sent, secret)
        self.assertIn("[vorname-1] becker", sent, "another surname stays readable")
        self.assertEqual((verdict.verdict, verdict.first_name), ("nicht_familie", "Tilda"))

    def test_txt_transcription_is_pseudonymised(self):
        path = self.tmp / "notiz.txt"
        path.write_text("Notiz für Tilda Beispielmann\nVertrag VS-2026-004711\n", encoding="utf-8")
        body = answer(transkript="Notiz für [VORNAME-1] [NACHNAME-1]\nVertrag [NUMMER-1]", titel="Notiz [VORNAME-1]")
        result = self.transcriber(message(body)).transcribe(
            TranscriptionRequest(path, DocumentMediaType.of(path), date(2026, 12, 2)))
        sent = self.sent()
        for secret in ("tilda", "beispielmann", "vs-2026-004711"):
            self.assertNotIn(secret, sent, secret)
        self.assertEqual(result.text, "Notiz für Tilda Beispielmann\nVertrag VS-2026-004711\n")
        self.assertEqual(result.titel, "Notiz Tilda")
        self.assertIsNotNone(result.pseudonymised)

    def test_broken_term_list_sends_nothing(self):
        broken = Pseudonymiser(broken="settings.toml [pseudonym]: kaputt (erfunden)")
        transcriber = self.transcriber(message(self.header_answer()), broken)
        with self.assertRaises(PseudonymError):
            transcriber.transcribe(self.header_request())
        self.assertEqual(self.client.calls, [])

    def test_unknown_placeholder_stores_nothing_and_is_paid(self):
        transcriber = self.transcriber(message(self.header_answer(titel="Brief an [PERSON-7]")))
        with self.assertRaises(PseudonymAnswerError) as caught:
            transcriber.transcribe(self.header_request())
        self.assertIsNotNone(caught.exception.usage, "a paid failure")
        self.assertNotIn("Tilda", str(caught.exception))

    def test_a_term_the_call_did_not_send_is_stored_with_a_notice(self):
        path = self.tmp / "Schriftwechsel Anfrage.mailtext"
        path.write_text("Sehr geehrte Damen und Herren, bitte um Rückruf.", encoding="utf-8")
        request = TranscriptionRequest(path, DocumentMediaType.of(path), date(2026, 12, 2),
                                       extracted=ExtractedText(path.read_text(encoding="utf-8")))
        transcriber = self.transcriber(message(self.header_answer(absender="Familie Beispielmann", titel="Anfrage",
                                                                  zusammenfassung="", referenzen=[])))
        with self.assertLogs("papierkram.documents.pseudonym", "WARNING"):
            result = transcriber.transcribe(request)
        self.assertEqual(result.absender, "Familie Beispielmann")
        self.assertEqual(result.pseudonym_unsent, ("NACHNAME",))

    def test_pdf_calls_are_not_pseudonymised(self):
        path = StatementPdfWriter().write(self.tmp / "brief.pdf", [[(50, 50, "Brief an Tilda")]])
        body = answer(transkript="<!-- Seite 1 -->\nBrief an Tilda", titel="Tilda")
        result = self.transcriber(message(body)).transcribe(
            TranscriptionRequest(path, DocumentMediaType.of(path), date(2026, 12, 2)))
        self.assertIsNone(result.pseudonymised)
        self.assertNotIn("datenschutz:", self.sent(), "a PDF call is not pseudonymised (not part of this package)")
        self.assertEqual(result.titel, "Tilda")
