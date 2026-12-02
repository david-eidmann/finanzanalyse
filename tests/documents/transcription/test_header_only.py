"""Locally extracted text (docx, xlsx, ...): the header-only API call, the bytes of such a file never
sent, the local route, the file-type mapping and the unchanged transcript prompt. Fake SDK, invented
data, no network."""
import hashlib
import json
from datetime import date
from pathlib import Path

from documents.transcription.fake_sdk_client import FakeSdkClient, answer, message
from papierkram.documents.localtext.extracted_text import ExtractedText
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.document_media_type import DocumentMediaType
from papierkram.documents.transcription.errors import (InvalidTranscriptionResponseError, NotPaperworkError,
                                                          TranscriptionError, TranscriptionRefusedError,
                                                          UnsupportedDocumentError)
from papierkram.documents.transcription.header_prompt import HeaderPrompt
from papierkram.documents.transcription.local_transcriber import LocalTranscriber
from papierkram.documents.transcription.ranged_transcriber import RangedTranscriber
from papierkram.documents.transcription.transcription_hints import TranscriptionHints
from papierkram.documents.transcription.transcription_prompt import TranscriptionPrompt
from papierkram.documents.transcription.transcription_request import TranscriptionRequest
from support.scratch_dirs import TempDirTestCase

TAGS = (("rechnung", "jede Rechnung"), ("haus", ""))
SHEET = "<!-- Blatt 1: Abrechnung -->\n\n| Posten | Betrag |\n|---|---|\n| Wasser | 123.45 |\n"


def header_answer(**fields) -> dict:
    data = answer(**fields)
    del data["transkript"]
    return data


class HeaderOnlyCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.xlsx = self.tmp / "abrechnung.xlsx"
        self.xlsx.write_bytes(b"PK\x03\x04 ORIGINALBYTES")

    def transcriber(self, outcome):
        self.client = FakeSdkClient(outcome)
        return RangedTranscriber(ClaudeTranscriber(self.client, "claude-sonnet-5-5"), max_tokens=64_000)

    def request(self, extracted=None, **kw):
        return TranscriptionRequest(self.xlsx, DocumentMediaType.of(self.xlsx), date(2026, 11, 30), known_tags=TAGS,
                                    extracted=extracted, **kw)


class HeaderOnlyCallTest(HeaderOnlyCase):
    def test_one_text_block_cut_notice_header_schema_full_text_with_notes(self):
        long_text = SHEET + "".join(f"| Zeile {i} | {i}.00 |\n" for i in range(6000))
        extracted = ExtractedText(long_text, notes=("Blatt „Leer“ ausgelassen.",))
        r = self.transcriber(message(header_answer(), input_tokens=20_000, output_tokens=300)).transcribe(
            self.request(extracted, hints=TranscriptionHints(title="Wasser")))
        self.assertEqual(len(self.client.calls), 1)
        params = self.client.calls[0]
        content = params["messages"][0]["content"]
        self.assertEqual([b["type"] for b in content], ["text"])          # no document or image block
        user = content[0]["text"]
        self.assertNotIn("ORIGINALBYTES", json.dumps(params))
        self.assertIn("abrechnung.xlsx (Excel-Tabelle)", user)
        self.assertIn("Titel: Wasser", user)
        sent = HeaderPrompt.sent_chars(extracted)
        self.assertLessEqual(sent, HeaderPrompt.HEADER_TEXT_CHARS)
        self.assertTrue(user.endswith(f"[… gekürzt: die ersten {sent:,} von {len(long_text):,} Zeichen]"
                                      .replace(",", ".")))
        self.assertNotIn(long_text[sent + 1:sent + 40], user)
        schema = params["output_config"]["format"]["schema"]
        self.assertNotIn("transkript", schema["properties"])
        self.assertEqual(schema["required"], list(TranscriptionPrompt.header_properties()))
        self.assertEqual(params["max_tokens"], HeaderPrompt.MAX_TOKENS)
        self.assertEqual(params["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertIn("`rechnung`: jede Rechnung", params["system"][0]["text"])
        self.assertNotIn("abrechnung.xlsx", params["system"][0]["text"])
        # the transcript: the whole local text, the notes in front
        self.assertTrue(r.text.startswith("> Hinweis: Blatt „Leer“ ausgelassen.\n> Hinweis: Kopfdaten"))
        self.assertTrue(r.text.endswith("\n\n" + long_text))
        self.assertEqual((r.titel, r.betrag_cent, r.seiten, r.quelle), ("Jahresabrechnung Strom 2026", 1234, None, "api"))
        self.assertEqual(r.prompt_version, HeaderPrompt.VERSION)
        self.assertEqual((r.input_tokens, r.output_tokens, r.usage.calls), (20_000, 300, 1))

    def test_short_text_is_sent_whole_without_notes(self):
        extracted = ExtractedText(SHEET)
        r = self.transcriber(message(header_answer())).transcribe(self.request(extracted))
        user = self.client.calls[0]["messages"][0]["content"][0]["text"]
        self.assertTrue(user.endswith(SHEET.rstrip("\n")))
        self.assertNotIn("gekürzt", user)
        self.assertEqual(r.text, SHEET)

    def test_extracted_file_without_extracted_text_is_never_sent(self):
        transcriber = self.transcriber(message(header_answer()))
        with self.assertRaises(TranscriptionError):
            transcriber.transcribe(self.request())
        self.assertEqual(self.client.calls, [])

    def test_failed_header_call_carries_its_usage(self):
        for outcome, error in ((message(stop_reason="refusal", input_tokens=5000, output_tokens=10),
                                TranscriptionRefusedError),
                               (message("kein json", input_tokens=5000, output_tokens=10),
                                InvalidTranscriptionResponseError)):
            with self.subTest(error=error.__name__):
                with self.assertRaises(error) as cm:
                    self.transcriber(outcome).transcribe(self.request(ExtractedText(SHEET)))
                self.assertEqual((cm.exception.usage.input_tokens, cm.exception.usage.output_tokens), (5000, 10))


class LocalRouteTest(HeaderOnlyCase):
    def test_local_transcriber_stores_text_and_notes_without_a_call(self):
        extracted = ExtractedText(SHEET, notes=("Abschrift gekürzt.",))
        hints = TranscriptionHints(title="Abrechnung", sender="Erfundene Stadtwerke")
        r = LocalTranscriber().transcribe(self.request(extracted, hints=hints))
        self.assertEqual(r.text, "> Hinweis: Abschrift gekürzt.\n\n" + SHEET)
        self.assertEqual((r.titel, r.absender, r.seiten, r.quelle, r.input_tokens), ("Abrechnung", "Erfundene Stadtwerke",
                                                                                     None, "lokal", 0))


class FileTypeTest(TempDirTestCase):
    def test_media_type_of_each_category(self):
        self.assertEqual(DocumentMediaType.of("brief.PDF"), DocumentMediaType.PDF)
        self.assertEqual(DocumentMediaType.of("tabelle.xlsx"), DocumentMediaType.EXTRACTED)
        self.assertTrue(DocumentMediaType.is_extracted(DocumentMediaType.of("termin.ics")))
        with self.assertRaises(NotPaperworkError) as cm:
            DocumentMediaType.of("skript.py")
        self.assertIn("skript.py", str(cm.exception))
        for name in ("paket.zip", "brief.rtf", "unbekannt.xyz"):
            with self.subTest(name=name), self.assertRaises(UnsupportedDocumentError) as cm:
                DocumentMediaType.of(name)
            self.assertNotIsInstance(cm.exception, NotPaperworkError)
            self.assertIn(name, str(cm.exception))


class TranscriptPromptUnchangedTest(TempDirTestCase):
    """the transcript prompt of PDFs, images and .txt is byte for byte what it was before the
    header-only call existed (TranscriptionPrompt.VERSION 3)"""

    def test_system_text_schema_and_user_text(self):
        prompt = TranscriptionPrompt(TAGS)
        blob = prompt.system_text() + "\x00" + json.dumps(prompt.schema(), ensure_ascii=False)
        self.assertEqual(hashlib.sha256(blob.encode()).hexdigest(),
                         "bc76153d66c8e0196efe3dd882750087aed66097e32ca61bccd807f09cb7b65c")
        hints = TranscriptionHints(date=date(2026, 1, 2), title="T", sender="S", tags=("a", "b"), note="N")
        request = TranscriptionRequest(Path("a.pdf"), DocumentMediaType.PDF, date(2026, 11, 30), hints=hints)
        self.assertEqual(hashlib.sha256(prompt.user_text(request, 3).encode()).hexdigest(),
                         "f4517031ca6bbe542e4ff56d772f04c8d98fc620c1dfa74f1b5484f633ff3246")
        self.assertEqual(TranscriptionPrompt.VERSION, 4)      # 4: classification (only with request.classification)
