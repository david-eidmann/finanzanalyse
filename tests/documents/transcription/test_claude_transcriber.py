"""ClaudeTranscriber against a fake SDK client: request building, result mapping, every named error,
and the API key never in a message or a log line. No network."""
import base64
import json
import logging
from datetime import date
from unittest import mock

import anthropic
from PIL import Image

from banking.pdf.statement_pdf_writer import StatementPdfWriter
from documents.transcription.fake_sdk_client import (FakeSdkClient, answer, connection_error, message,
                                                     status_error)
from finanzanalyse.documents.transcription.claude_transcriber import ClaudeTranscriber
from finanzanalyse.documents.transcription.document_limits import DocumentLimits
from finanzanalyse.documents.transcription.document_media_type import DocumentMediaType
from finanzanalyse.documents.transcription.errors import (ApiAuthenticationError, ApiCallError,
                                                          DocumentTooLargeError,
                                                          InvalidTranscriptionResponseError,
                                                          TranscriptionRefusedError,
                                                          TranscriptionTruncatedError,
                                                          UnreadableDocumentError)
from finanzanalyse.documents.transcription.secret_scrubber import SecretScrubber
from finanzanalyse.documents.transcription.transcription_hints import TranscriptionHints
from finanzanalyse.documents.transcription.transcription_prompt import TranscriptionPrompt
from finanzanalyse.documents.transcription.transcription_request import TranscriptionRequest
from support.scratch_dirs import TempDirTestCase

INVENTED_KEY = "sk-ant-api03-ERFUNDEN0000testschluessel0000xyz"
TAGS = (("rechnung", "jede Rechnung"), ("haus", "das Wohnhaus"))


class TranscriberCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.pdf = StatementPdfWriter().write(self.tmp / "Scan_0012.pdf", [
            [(50, 50, "Beispielwerke GmbH"), (50, 80, "Jahresabrechnung 2026")],
            [(50, 50, "Seite zwei")]])

    def transcriber(self, outcome, **kw):
        self.client = FakeSdkClient(outcome)
        return ClaudeTranscriber(self.client, "claude-sonnet-5-5", scrubber=SecretScrubber(INVENTED_KEY), **kw)

    def request(self, path=None, **kw):
        path = path or self.pdf
        kw.setdefault("known_tags", TAGS)
        return TranscriptionRequest(path=path, media_type=DocumentMediaType.of(path), today=date(2026, 11, 29), **kw)


class RequestBuildingTest(TranscriberCase):
    def test_pdf_goes_as_base64_document_block_before_the_text(self):
        self.transcriber(message()).transcribe(self.request(hints=TranscriptionHints(title="Abrechnung")))
        params = self.client.calls[0]
        content = params["messages"][0]["content"]
        self.assertEqual(content[0]["type"], "document")
        self.assertEqual(content[0]["source"]["media_type"], "application/pdf")
        self.assertEqual(base64.standard_b64decode(content[0]["source"]["data"]), self.pdf.read_bytes())
        self.assertEqual(content[1]["type"], "text")
        self.assertIn("Scan_0012.pdf (PDF, 2 Seiten)", content[1]["text"])
        self.assertIn("Titel: Abrechnung", content[1]["text"])
        self.assertIn("2026-11-29", content[1]["text"])

    def test_static_system_prompt_with_tags_schema_streaming_options(self):
        self.transcriber(message(), max_tokens=50000).transcribe(self.request())
        params = self.client.calls[0]
        self.assertEqual(params["model"], "claude-sonnet-5-5")
        self.assertEqual(params["max_tokens"], 50000)
        system = params["system"][0]
        self.assertEqual(system["cache_control"], {"type": "ephemeral"})
        self.assertIn("`rechnung`: jede Rechnung", system["text"])
        self.assertNotIn("Scan_0012", system["text"])  # per-document text stays out of the cached part
        fmt = params["output_config"]["format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertEqual(next(iter(fmt["schema"]["properties"])), "transkript")
        self.assertEqual(params["output_config"]["effort"], ClaudeTranscriber.EFFORT)
        self.assertEqual((params["fallbacks"], params["betas"]), ("default", [ClaudeTranscriber.FALLBACK_BETA]))
        self.assertNotIn("thinking", params)

    def test_fallback_can_be_switched_off(self):
        self.transcriber(message(), refusal_fallback=False).transcribe(self.request())
        self.assertNotIn("fallbacks", self.client.calls[0])

    def test_png_goes_as_image_block(self):
        png = self.tmp / "foto.png"
        Image.new("RGB", (40, 30), "white").save(png)
        result = self.transcriber(message()).transcribe(self.request(png))
        block = self.client.calls[0]["messages"][0]["content"][0]
        self.assertEqual((block["type"], block["source"]["media_type"]), ("image", "image/png"))
        self.assertEqual(result.seiten, 1)

    def test_text_file_goes_as_text(self):
        txt = self.tmp / "notiz.txt"
        txt.write_text("Erfundene Notiz über einen Zählerstand", encoding="utf-8")
        self.transcriber(message()).transcribe(self.request(txt))
        block = self.client.calls[0]["messages"][0]["content"][0]
        self.assertEqual(block["type"], "text")
        self.assertIn("Erfundene Notiz", block["text"])

    def test_request_model_overrides_the_default(self):
        self.transcriber(message(model="claude-opus-5-5")).transcribe(self.request(model="claude-opus-5-5"))
        self.assertEqual(self.client.calls[0]["model"], "claude-opus-5-5")


class ResultMappingTest(TranscriberCase):
    def test_fields_dates_tokens(self):
        r = self.transcriber(message(cache_read=200, cache_write=100)).transcribe(self.request())
        self.assertTrue(r.text.startswith("<!-- Seite 1 -->") and r.text.endswith("|\n"))
        self.assertEqual((r.datum, r.faellig, r.frist), (date(2026, 11, 14), date(2026, 12, 1), None))
        self.assertEqual((r.absender, r.betrag_cent, r.tags), ("Beispielwerke GmbH", 1234, ("rechnung", "haus")))
        self.assertEqual(r.referenzen, (("Kundennummer", "K-000123"),))
        self.assertEqual((r.quelle, r.modell, r.prompt_version), ("api", "claude-sonnet-5-5", TranscriptionPrompt.VERSION))
        self.assertEqual((r.input_tokens, r.output_tokens, r.seiten), (3300, 800, 2))

    def test_nulls_become_empty_texts_and_tags_are_deduplicated(self):
        data = answer(absender=None, datum=None, betrag_cent=None, tags=["Haus", "haus", " "], referenzen=[])
        r = self.transcriber(message(data)).transcribe(self.request())
        self.assertEqual((r.absender, r.datum, r.betrag_cent, r.tags, r.referenzen), ("", None, None, ("Haus",), ()))

    def test_no_date_on_the_paper_takes_the_hint_date_but_the_paper_wins(self):
        hints = TranscriptionHints(date=date(2021, 1, 18))
        undated = self.transcriber(message(answer(datum=None))).transcribe(self.request(hints=hints))
        self.assertEqual(undated.datum, date(2021, 1, 18))
        dated = self.transcriber(message(answer())).transcribe(self.request(hints=hints))
        self.assertEqual(dated.datum, date(2026, 11, 14))

    def test_fallback_model_is_recorded_and_text_before_the_switch_dropped(self):
        from types import SimpleNamespace as N
        blocks = [N(type="text", text='{"transkript": "abgebro'), N(type="fallback"),
                  N(type="text", text=json.dumps(answer()))]
        r = self.transcriber(message(blocks=blocks, model="claude-sonnet-5")).transcribe(self.request())
        self.assertEqual(r.modell, "claude-sonnet-5")
        self.assertEqual(r.titel, "Jahresabrechnung Strom 2026")


class NamedErrorTest(TranscriberCase):
    def test_refusal(self):
        with self.assertRaises(TranscriptionRefusedError) as cm:
            self.transcriber(message(stop_reason="refusal", category="cyber")).transcribe(self.request())
        self.assertIn("Scan_0012.pdf", str(cm.exception))
        self.assertIn("cyber", str(cm.exception))

    def test_max_tokens_is_truncated_never_a_result(self):
        with self.assertRaises(TranscriptionTruncatedError) as cm:
            self.transcriber(message(stop_reason="max_tokens")).transcribe(self.request())
        self.assertIn("Scan_0012.pdf", str(cm.exception))

    def test_unexpected_stop_reason_and_bad_json(self):
        for outcome in (message(stop_reason="pause_turn"), message("kein json"),
                        message(answer(datum="14.11.2026")), message(answer(transkript="  ")),
                        message(answer(betrag_cent="12,34"))):
            with self.subTest(outcome=outcome.content[-1].text[:30]):
                with self.assertRaises(InvalidTranscriptionResponseError):
                    self.transcriber(outcome).transcribe(self.request())

    def test_too_many_bytes_checked_before_the_call(self):
        with mock.patch.object(DocumentLimits, "REQUEST_BYTES", DocumentLimits.PROMPT_RESERVE_BYTES + 100):
            with self.assertRaises(DocumentTooLargeError) as cm:
                self.transcriber(message()).transcribe(self.request())
        self.assertIn("Scan_0012.pdf", str(cm.exception))
        self.assertEqual(self.client.calls, [])

    def test_too_many_pages_checked_before_the_call(self):
        with self.assertRaises(DocumentTooLargeError):
            self.transcriber(message()).transcribe(self.request(pages=601))
        self.assertEqual(self.client.calls, [])

    def test_image_too_wide(self):
        png = self.tmp / "panorama.png"
        Image.new("1", (8001, 2)).save(png)
        with self.assertRaises(DocumentTooLargeError):
            self.transcriber(message()).transcribe(self.request(png))
        self.assertEqual(self.client.calls, [])

    def test_broken_pdf_and_image(self):
        bad_pdf = self.tmp / "kaputt.pdf"
        bad_pdf.write_bytes(b"%PDF-1.4 erfunden, kein PDF")
        bad_png = self.tmp / "kaputt.png"
        bad_png.write_bytes(b"kein Bild")
        for path in (bad_pdf, bad_png):
            with self.subTest(path=path.name), self.assertRaises(UnreadableDocumentError):
                self.transcriber(message()).transcribe(self.request(path))

    def test_a_refused_key_says_where_it_is_expected_and_never_the_key(self):
        where = "CLAUDE_API_KEY in C:/erfunden/repo/.env"
        for cls, status in ((anthropic.AuthenticationError, 401), (anthropic.PermissionDeniedError, 403)):
            with self.subTest(status=status), self.assertRaises(ApiAuthenticationError) as cm:
                error = status_error(cls, status, f"invalid x-api-key {INVENTED_KEY}")
                self.transcriber(error, key_location=where).transcribe(self.request())
            text = str(cm.exception)
            self.assertIn(f"({status})", text)
            self.assertIn(where, text)
            self.assertNotIn("sk-ant-", text)
            self.assertNotIn(INVENTED_KEY[-8:], text)
            self.assertFalse(cm.exception.retryable)

    def test_api_errors_are_named_and_carry_no_key(self):
        cases = [
            (status_error(anthropic.AuthenticationError, 401, f"invalid x-api-key {INVENTED_KEY}"), 401, False),
            (status_error(anthropic.RateLimitError, 429, "rate limited"), 429, True),
            (status_error(anthropic.BadRequestError, 400, f"bad request, key was {INVENTED_KEY}"), 400, False),
            (status_error(anthropic.InternalServerError, 529, f"overloaded {INVENTED_KEY}"), 529, True),
            (status_error(anthropic.NotFoundError, 404, "model not found"), 404, False),
            (connection_error(f"connect failed for sk-ant-other0000000000key"), None, True),
        ]
        with self.assertLogs("finanzanalyse", level=logging.DEBUG) as logs:
            logging.getLogger("finanzanalyse.test").debug("start")
            for error, status, retryable in cases:
                with self.subTest(status=status):
                    with self.assertRaises(ApiCallError) as cm:
                        self.transcriber(error).transcribe(self.request())
                    text = str(cm.exception)
                    self.assertIn("Scan_0012.pdf", text)
                    self.assertNotIn(INVENTED_KEY, text)
                    self.assertNotIn("sk-ant-", text)
                    self.assertEqual((cm.exception.status, cm.exception.retryable), (status, retryable))
                    self.assertIsNone(cm.exception.__cause__)
                    self.assertIsNone(cm.exception.__context__, "no SDK exception (request headers) on the chain")
        self.assertNotIn(INVENTED_KEY, "\n".join(logs.output))
        self.assertNotIn(INVENTED_KEY, repr(self.transcriber(message())))
