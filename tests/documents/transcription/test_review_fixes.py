"""Fixes after the archive review (commit 027bdae), transcription side: page markers checked against
the page count (M1), transport and SDK errors named (M2), tokens of unused answers kept on the error
(M8), the endpoint fixed against ANTHROPIC_BASE_URL (M12), cache-token prices, a damaged PDF named,
a quoted .env value with a comment. No network: FakeSdkClient, the SDK client is never called."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import anthropic
import httpx2

from banking.pdf.statement_pdf_writer import StatementPdfWriter
from documents.transcription.fake_sdk_client import URL, FakeSdkClient, answer, message
from finanzanalyse.core.config import Config
from finanzanalyse.documents.transcription.api_key_source import ApiKeySource
from finanzanalyse.documents.transcription.claude_transcriber import ClaudeTranscriber
from finanzanalyse.documents.transcription.document_media_type import DocumentMediaType
from finanzanalyse.documents.transcription.errors import (ApiCallError, InvalidTranscriptionResponseError,
                                                          TranscriptionIncompleteError, TranscriptionRefusedError,
                                                          TranscriptionSettingsError, TranscriptionTruncatedError,
                                                          UnreadableDocumentError)
from finanzanalyse.documents.transcription.local_text_extractor import LocalTextExtractor
from finanzanalyse.documents.transcription.model_catalog import ModelCatalog
from finanzanalyse.documents.transcription.page_markers import PageMarkers
from finanzanalyse.documents.transcription.secret_scrubber import SecretScrubber
from finanzanalyse.documents.transcription.transcriber_factory import TranscriberFactory
from finanzanalyse.documents.transcription.transcription_request import TranscriptionRequest
from support.scratch_dirs import TempDirTestCase

INVENTED_KEY = "sk-ant-api03-ERFUNDEN3333reviewtest3333ghi"


class ReviewCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.pdf = StatementPdfWriter().write(self.tmp / "Mahnung.pdf", [
            [(50, 50, "Erfundene Mahnung Seite eins")], [(50, 50, "Seite zwei")], [(50, 50, "Seite drei")]])

    def transcribe(self, outcome):
        client = FakeSdkClient(outcome)
        transcriber = ClaudeTranscriber(client, "claude-sonnet-5-5", scrubber=SecretScrubber(INVENTED_KEY))
        return transcriber.transcribe(TranscriptionRequest(self.pdf, DocumentMediaType.PDF, date(2026, 11, 20)))


class PageCheckTest(ReviewCase):
    def test_missing_pages_are_a_named_error_with_the_retry_hint_and_the_tokens(self):
        partial = answer(transkript="<!-- Seite 1 -->\n\nErfundene Mahnung\n\n<!-- Seite 3 -->\n\nEnde")
        with self.assertRaises(TranscriptionIncompleteError) as cm:
            self.transcribe(message(partial, input_tokens=4000, output_tokens=900))
        text = str(cm.exception)
        self.assertIn("Mahnung.pdf: Abschrift unvollständig: Seite(n) 2 von 3 fehlen", text)
        self.assertIn("--modell claude-opus-5-5", text)
        self.assertEqual((cm.exception.usage.input_tokens, cm.exception.usage.output_tokens), (4000, 900))

    def test_all_pages_pass(self):
        full = answer(transkript="<!-- Seite 1 -->\n\na\n\n<!-- Seite 2 -->\n\nb\n\n<!--Seite 3-->\n\nc")
        self.assertEqual(self.transcribe(message(full)).seiten, 3)

    def test_markers(self):
        self.assertEqual(PageMarkers.missing("<!-- Seite 1 -->\nx\n", 2), [2])
        self.assertEqual(PageMarkers.missing("<!-- Seite 1 -->\n<!-- Seite 3 -->\n", 3), [2])
        self.assertEqual(PageMarkers.missing("nur Text\n", 2), [1, 2])
        self.assertEqual(PageMarkers.marker(4), "<!-- Seite 4 -->")
        self.assertEqual(PageMarkers.found(PageMarkers.marker(4)), {4})

    def test_harmless_marker_variants_are_accepted(self):
        text = ("<!-- Seite 1 von 3 -->\na\n  <!--  seite 2  -->  \nb\n"
                "| Posten | Betrag | <!-- SEITE 3/3 --> |\nc\n")
        self.assertEqual(PageMarkers.missing(text, 3), [])
        self.assertEqual(PageMarkers.missing("x <!-- Seite 2 --> im Satz\n<!-- Seite 1 -->", 2), [])

    def test_a_single_page_or_image_without_marker_is_complete(self):
        self.assertEqual(PageMarkers.missing("Erfundener Text ohne Marker.\n", 1), [])
        from PIL import Image
        png = self.tmp / "quittung.png"
        Image.new("RGB", (20, 10), "white").save(png)
        transcriber = ClaudeTranscriber(FakeSdkClient(message(answer(transkript="Erfundene Quittung ohne Marker"))),
                                        "claude-sonnet-5-5", scrubber=SecretScrubber(INVENTED_KEY))
        request = TranscriptionRequest(png, DocumentMediaType.of(png), date(2026, 11, 20))
        self.assertEqual(transcriber.transcribe(request).seiten, 1)


class UnusedCallsCountTest(ReviewCase):
    def test_refused_truncated_and_unusable_answers_carry_their_tokens(self):
        cases = [(message(stop_reason="refusal", output_tokens=5000), TranscriptionRefusedError, 5000),
                 (message('{"transkript": "<!-- Seite 1 -->', stop_reason="max_tokens", output_tokens=64000),
                  TranscriptionTruncatedError, 64000),
                 (message("kein json", output_tokens=700), InvalidTranscriptionResponseError, 700)]
        for outcome, error, tokens in cases:
            with self.subTest(error=error.__name__):
                with self.assertRaises(error) as cm:
                    self.transcribe(outcome)
                usage = cm.exception.usage
                self.assertEqual((usage.model, usage.output_tokens), ("claude-sonnet-5-5", tokens))
                self.assertGreater(usage.cost(), 0)

    def test_cache_tokens_are_priced_at_their_own_rates(self):
        # sonnet 5.5: input 2, cache write 2 * 1.25, cache read 0.10, output 10 USD per million
        self.assertEqual(ModelCatalog.cost("claude-sonnet-5-5", 1_000_000, 0, cache_read_tokens=1_000_000),
                         Decimal("0.10"))
        self.assertEqual(ModelCatalog.cost("claude-sonnet-5-5", 1_000_000, 0, cache_write_tokens=1_000_000),
                         Decimal("2.5"))
        self.assertEqual(ModelCatalog.cost("claude-opus-5-5", 3_000_000, 1_000_000, 1_000_000, 1_000_000),
                         Decimal("4") + Decimal("5") + Decimal("0.20") + Decimal("20"))
        r = self.transcribe(message(answer(transkript="<!-- Seite 1 -->\na\n<!-- Seite 2 -->\nb\n<!-- Seite 3 -->\nc"),
                                    input_tokens=2000, cache_read=100_000, output_tokens=8000))
        self.assertEqual((r.input_tokens, r.cache_read_tokens), (102_000, 100_000))
        self.assertEqual(r.usage.cost(), (Decimal(2000 * 2) + Decimal(100_000) * Decimal("0.10") + 8000 * 10)
                         / 1_000_000)


class TransportErrorTest(ReviewCase):
    def test_connection_lost_while_reading_and_bad_responses_are_named(self):
        request = httpx2.Request("POST", URL)
        cases = [httpx2.ReadTimeout("The read operation timed out", request=request),
                 httpx2.RemoteProtocolError("peer closed connection", request=request),
                 anthropic.APIResponseValidationError(httpx2.Response(200, request=request), None,
                                                      message="unerwartete Antwort")]
        for error in cases:
            with self.subTest(error=type(error).__name__):
                with self.assertRaises(ApiCallError) as cm:
                    self.transcribe(error)
                self.assertTrue(cm.exception.retryable)
                self.assertIn(f"Mahnung.pdf: ", str(cm.exception))
                self.assertIn(type(error).__name__, str(cm.exception))
                self.assertIsNone(cm.exception.__context__)
                self.assertIsNone(cm.exception.__cause__)


class DamagedPdfTest(ReviewCase):
    def test_any_parser_exception_becomes_a_named_unreadable_error(self):
        for raised in (TypeError("'NoneType' object is not subscriptable"), KeyError("Root"), ValueError("bad")):
            with self.subTest(error=type(raised).__name__):
                with mock.patch("pdfplumber.open", side_effect=raised):
                    with self.assertRaises(UnreadableDocumentError) as cm:
                        LocalTextExtractor().extract(self.pdf)
                self.assertIn("Mahnung.pdf: PDF lässt sich nicht lesen (", str(cm.exception))
                self.assertIn(type(raised).__name__, str(cm.exception))

    def test_an_error_of_close_never_replaces_the_result(self):
        def broken_pdf(pages=None, text_error=None):
            page = SimpleNamespace(extract_text=mock.Mock(side_effect=text_error, return_value="Erfundener Text"))
            pdf = mock.Mock(close=mock.Mock(side_effect=TypeError("close kaputt")))
            if pages is None:
                type(pdf).pages = mock.PropertyMock(side_effect=ValueError("Seitenbaum kaputt"))
            else:
                pdf.pages = [page] * pages
            return pdf

        cases = [(broken_pdf(), "ValueError"), (broken_pdf(1, KeyError("Font")), "KeyError")]
        for pdf, reason in cases:
            with self.subTest(reason=reason), mock.patch("pdfplumber.open", return_value=pdf):
                with self.assertRaises(UnreadableDocumentError) as cm:
                    LocalTextExtractor().extract(self.pdf)
                self.assertIn(reason, str(cm.exception))
        with mock.patch("pdfplumber.open", return_value=broken_pdf(2)):
            self.assertEqual(LocalTextExtractor().extract(self.pdf)[1], 2)
            self.assertEqual(LocalTextExtractor().page_count(self.pdf), 2)


class EndpointTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        env_file = self.tmp / ".env"
        env_file.write_text(f"CLAUDE_API_KEY={INVENTED_KEY}\n", encoding="utf-8")
        patcher = mock.patch.object(TranscriberFactory, "key_source", return_value=ApiKeySource(env_file, environ={}))
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def ctx(**dokumente):
        return SimpleNamespace(config=Config.from_dict({"dokumente": dokumente} if dokumente else {}))

    def test_environment_cannot_redirect_the_documents(self):
        with mock.patch.dict("os.environ", {"ANTHROPIC_BASE_URL": "https://abfang.invalid",
                                            "ANTHROPIC_API_KEY": "sk-ant-api03-FREMD0000000000000000"}):
            t = TranscriberFactory.create(self.ctx(), None, local=False)
        self.assertEqual(str(t._client.base_url).rstrip("/"), "https://api.anthropic.com")
        self.assertEqual(t._client.api_key, INVENTED_KEY)

    def test_only_the_setting_changes_the_endpoint(self):
        t = TranscriberFactory.create(self.ctx(api_url="https://proxy.example.invalid"), None, local=False)
        self.assertEqual(str(t._client.base_url).rstrip("/"), "https://proxy.example.invalid")
        with self.assertRaises(TranscriptionSettingsError):
            TranscriberFactory.create(self.ctx(api_url="http://unverschluesselt.invalid"), None, local=False)


class EnvFileTest(TempDirTestCase):
    def test_quoted_value_followed_by_a_comment(self):
        env_file = self.tmp / ".env"
        for line in (f'CLAUDE_API_KEY="{INVENTED_KEY}" # von der Konsole',
                     f"CLAUDE_API_KEY='{INVENTED_KEY}'#kommentar", f'CLAUDE_API_KEY="{INVENTED_KEY}"',
                     f"CLAUDE_API_KEY={INVENTED_KEY} # kommentar"):
            with self.subTest(line=line[:20]):
                env_file.write_text(line + "\n", encoding="utf-8")
                self.assertEqual(ApiKeySource(env_file, environ={}).read(), INVENTED_KEY)
