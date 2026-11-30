"""A long PDF in page ranges: the plan, the request of a range call (the whole PDF cached for an hour,
the range named), a short document's request unchanged byte for byte, the merge of the parts into
one result with the right cost, and every failure carrying the usage of ALL calls made (money spent
is never lost, nothing partial stored). Plus the PDF whose page count is unknown locally. No
network: FakeSdkClient answers one canned message per call."""
import base64
import dataclasses
import json
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

import anthropic

from banking.pdf.statement_pdf_writer import StatementPdfWriter
from documents.transcription.fake_sdk_client import FakeSdkClient, answer, message, status_error
from finanzanalyse.documents.intake.retrying_transcriber import RetryingTranscriber
from finanzanalyse.documents.transcription.claude_transcriber import ClaudeTranscriber
from finanzanalyse.documents.transcription.document_media_type import DocumentMediaType
from finanzanalyse.documents.transcription.errors import (DocumentTooLongError, TranscriptionIncompleteError,
                                                          TranscriptionStoppedError, TranscriptionTruncatedError)
from finanzanalyse.documents.transcription.model_catalog import ModelCatalog
from finanzanalyse.documents.transcription.page_markers import PageMarkers
from finanzanalyse.documents.transcription.page_range import PageRange
from finanzanalyse.documents.transcription.page_ranges import PageRanges
from finanzanalyse.documents.transcription.ranged_transcriber import RangedTranscriber
from finanzanalyse.documents.transcription.secret_scrubber import SecretScrubber
from finanzanalyse.documents.transcription.transcription_prompt import TranscriptionPrompt
from finanzanalyse.documents.transcription.transcription_request import TranscriptionRequest
from finanzanalyse.documents.transcription.transcription_usage import TranscriptionUsage
from support.scratch_dirs import TempDirTestCase

INVENTED_KEY = "sk-ant-api03-ERFUNDEN5555rangetest5555jkl"
TAGS = (("vertrag", "Verträge"),)
MAX_TOKENS = 20_000          # capacity 0.8 x 20000 - 4000 = 12000 tokens = 7 sparse pages a part
SONNET, OPUS = "claude-sonnet-5-5", "claude-opus-5-5"
PDF_INPUT = 30_000           # invented input tokens of the whole PDF


def pages_answer(first: int, last: int, **fields) -> dict:
    text = "\n\n".join(f"{PageMarkers.marker(n)}\n\nErfundener Text der Seite {n}" for n in range(first, last + 1))
    return answer(transkript=text, **fields)


def part_message(first: int, last: int, model: str = SONNET, first_call: bool = False, **fields):
    """a range answer: the first call writes the PDF into the 1-hour cache, the others read it"""
    cache = dict(cache_write=PDF_INPUT, cache_write_1h=PDF_INPUT) if first_call else dict(cache_read=PDF_INPUT)
    return message(pages_answer(first, last, **fields), model=model, input_tokens=300,
                   output_tokens=1500 * (last - first + 1), **cache)


class RangeCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.pdf = StatementPdfWriter().write(self.tmp / "Vertrag_lang.pdf",
                                              [[(50, 50, f"Erfundene Seite {n}")] for n in range(1, 22)])
        self.short = StatementPdfWriter().write(self.tmp / "Brief.pdf", [[(50, 50, "Erfundener Brief")],
                                                                         [(50, 50, "Seite zwei")]])

    def claude(self, outcomes):
        self.client = FakeSdkClient(outcomes)
        return ClaudeTranscriber(self.client, SONNET, max_tokens=MAX_TOKENS, scrubber=SecretScrubber(INVENTED_KEY))

    def request(self, path=None, **kw):
        path = path or self.pdf
        kw.setdefault("known_tags", TAGS)
        if path == self.pdf:
            kw.setdefault("pages", 21)
        return TranscriptionRequest(path=path, media_type=DocumentMediaType.of(path), today=date(2026, 11, 30), **kw)

    def user_text(self, call: int) -> str:
        return self.client.calls[call]["messages"][0]["content"][1]["text"]


class PlanTest(RangeCase):
    def test_numbers_at_64000_tokens(self):
        counts = {n: [r.count for r in PageRanges.plan("x.pdf", n, None, 64_000)] for n in (37, 40, 44, 83, 130)}
        self.assertEqual(counts, {37: [37], 40: [20, 20], 44: [22, 22], 83: [28, 28, 27], 130: [26] * 5})
        ranges = PageRanges.plan("x.pdf", 83, None, 64_000)
        self.assertEqual([(r.first, r.last) for r in ranges], [(1, 28), (29, 56), (57, 83)])

    def test_dense_pages_need_more_calls_and_a_page_alone_too_long_is_refused_before_any_call(self):
        dense = "".join(f"{PageMarkers.marker(n)}\n" + "x" * 30_000 + "\n" for n in range(1, 11))  # 10000 tokens a page
        self.assertEqual(len(PageRanges.plan("x.pdf", 10, dense, 64_000)), 3)
        too_dense = PageMarkers.marker(1) + "\n" + "x" * 200_000       # one page: 66667 tokens
        with self.assertRaises(DocumentTooLongError):
            PageRanges.plan("x.pdf", 2, too_dense, 64_000)

    def test_page_guess_from_size_errs_on_the_expensive_side(self):
        self.assertEqual((PageRanges.pages_from_size(1), PageRanges.pages_from_size(2_000_001)), (1, 41))


class RangeCallTest(RangeCase):
    def test_range_call_caches_system_and_whole_pdf_for_an_hour_and_names_the_range(self):
        result = self.claude(part_message(8, 14, first_call=True)).transcribe(self.request(page_range=PageRange(8, 14)))
        params = self.client.calls[0]
        hour = {"type": "ephemeral", "ttl": "1h"}
        self.assertEqual(params["system"][0]["cache_control"], hour)
        document = params["messages"][0]["content"][0]
        self.assertEqual(document["cache_control"], hour)
        self.assertEqual(base64.standard_b64decode(document["source"]["data"]), self.pdf.read_bytes())  # whole PDF
        self.assertEqual(json.dumps(params).count('"cache_control"'), 2)        # 2 of the 4 breakpoints
        text = self.user_text(0)
        self.assertIn("(PDF, 21 Seiten)", text)
        self.assertIn("nur die Seiten 8 bis 14 von 21", text)
        self.assertIn("<!-- Seite 8 --> … <!-- Seite 14 -->", text)
        self.assertNotIn("Schreib das Dokument vollständig ab", text)
        self.assertEqual((result.seiten, result.usage.cache_write_long_tokens, result.usage.calls), (21, PDF_INPUT, 1))

    def test_the_cached_prefix_is_the_same_in_every_range_call(self):
        transcriber = self.claude([part_message(1, 7), part_message(8, 14)])
        transcriber.transcribe(self.request(page_range=PageRange(1, 7)))
        transcriber.transcribe(self.request(page_range=PageRange(8, 14)))
        first, second = self.client.calls
        self.assertEqual(first["system"], second["system"])
        self.assertEqual(first["messages"][0]["content"][0], second["messages"][0]["content"][0])
        self.assertEqual(first["output_config"], second["output_config"])
        self.assertNotEqual(self.user_text(0), self.user_text(1))

    def test_short_document_request_is_unchanged_byte_for_byte_and_one_call(self):
        ranged = RangedTranscriber(self.claude(message()), MAX_TOKENS)
        result = ranged.transcribe(self.request(self.short))
        prompt = TranscriptionPrompt(TAGS)
        expected = {
            "model": SONNET, "max_tokens": MAX_TOKENS,
            "system": [{"type": "text", "text": prompt.system_text(), "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": [
                {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                "data": base64.standard_b64encode(self.short.read_bytes()).decode()}},
                {"type": "text", "text": "Dokument: Brief.pdf (PDF, 2 Seiten). Heute ist der 2026-11-30.\n"
                                         "Schreib das Dokument vollständig ab und fülle die Felder."}]}],
            "output_config": {"effort": "medium", "format": {"type": "json_schema", "schema": prompt.schema()}},
            "betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        self.assertEqual(len(self.client.calls), 1)
        self.assertEqual(json.dumps(self.client.calls[0], ensure_ascii=False), json.dumps(expected, ensure_ascii=False))
        self.assertEqual((result.seiten, result.usage.calls), (2, 1))

    def test_pages_outside_the_range_are_cut_off_pages_of_the_range_must_all_be_there(self):
        result = self.claude(part_message(7, 15)).transcribe(self.request(page_range=PageRange(8, 14)))
        self.assertEqual(PageMarkers.found(result.text), set(range(8, 15)))
        self.assertNotIn("Seite 15", result.text)
        self.assertNotIn("Seite 7\n", result.text)
        with self.assertRaises(TranscriptionIncompleteError) as cm:
            self.claude(part_message(8, 13)).transcribe(self.request(page_range=PageRange(8, 14)))
        self.assertIn("Seite(n) 14 von 21", str(cm.exception))
        self.assertEqual(cm.exception.usage.output_tokens, 1500 * 6)      # the paid call is not lost

    def test_page_count_unknown_never_reopens_the_file_and_needs_markers_without_gap(self):
        def no_reading(*_):
            raise AssertionError("the failed local reader must not open the file again")

        extractor = SimpleNamespace(page_count=no_reading, extract=no_reading)
        for answered, pages in ((pages_answer(1, 3), 3), (answer(transkript="<!-- Seite 1 -->\n\na\n\n<!-- Seite 3 -->\n\nc"), None)):
            client = FakeSdkClient(message(answered))
            transcriber = ClaudeTranscriber(client, SONNET, scrubber=SecretScrubber(INVENTED_KEY), extractor=extractor)
            request = self.request(self.short, local_unreadable=True)
            with self.subTest(pages=pages):
                if pages is None:
                    with self.assertRaises(TranscriptionIncompleteError) as cm:
                        transcriber.transcribe(request)
                    self.assertIsNotNone(cm.exception.usage)
                else:
                    self.assertEqual(transcriber.transcribe(request).seiten, pages)
                self.assertNotIn("ttl", json.dumps(client.calls[0]["system"]))

    def test_a_range_needs_a_known_page_count(self):
        with self.assertRaises(ValueError):
            self.request(self.short, page_range=PageRange(1, 2))          # pages unknown
        with self.assertRaises(ValueError):
            self.request(page_range=PageRange(20, 22))


class RangedTranscriberTest(RangeCase):
    def ranged(self, outcomes, gate=None):
        return RangedTranscriber(self.claude(outcomes), MAX_TOKENS, gate=gate)

    def test_three_ranges_merge_into_one_result_with_continuous_pages_and_the_cost_of_every_call(self):
        outcomes = [part_message(1, 7, first_call=True),
                    part_message(8, 14, model=OPUS, titel="Anderer Titel"),       # e.g. answered by another model
                    part_message(15, 21, datum="2020-01-01")]
        result = self.ranged(outcomes).transcribe(self.request())
        self.assertEqual(len(self.client.calls), 3)
        self.assertIn("Seiten 8 bis 14", self.user_text(1))
        numbers = [int(n) for n in PageMarkers.PATTERN.findall(result.text)]
        self.assertEqual(numbers, list(range(1, 22)))
        self.assertEqual((result.seiten, result.titel, result.datum, result.modell),
                         (21, "Jahresabrechnung Strom 2026", date(2026, 11, 14), SONNET))     # fields of part 1
        usage = result.usage
        self.assertEqual(usage.calls, 3)
        self.assertEqual((result.input_tokens, result.output_tokens), (3 * PDF_INPUT + 900, 1500 * 21))
        self.assertEqual((result.cache_write_tokens, result.cache_read_tokens), (PDF_INPUT, 2 * PDF_INPUT))
        expected = (ModelCatalog.cost(SONNET, PDF_INPUT + 300, 1500 * 7, PDF_INPUT, 0, PDF_INPUT)
                    + ModelCatalog.cost(OPUS, PDF_INPUT + 300, 1500 * 7, 0, PDF_INPUT)
                    + ModelCatalog.cost(SONNET, PDF_INPUT + 300, 1500 * 7, 0, PDF_INPUT))
        self.assertEqual(usage.cost(), expected)

    def test_a_failing_second_range_fails_the_document_with_the_usage_of_both_calls(self):
        outcomes = [part_message(1, 7, first_call=True),
                    message(pages_answer(8, 10), stop_reason="max_tokens", input_tokens=300, output_tokens=MAX_TOKENS,
                            cache_read=PDF_INPUT)]
        with self.assertRaises(TranscriptionTruncatedError) as cm:
            self.ranged(outcomes).transcribe(self.request())
        self.assertEqual(len(self.client.calls), 2)                            # part 3 never sent
        self.assertIn("Teil 2/3 (Seiten 8-14)", str(cm.exception))
        self.assertEqual(cm.exception.max_tokens, MAX_TOKENS)
        usage = cm.exception.usage
        self.assertEqual((usage.calls, usage.output_tokens), (2, 1500 * 7 + MAX_TOKENS))
        self.assertEqual(usage.cost(), ModelCatalog.cost(SONNET, PDF_INPUT + 300, 1500 * 7, PDF_INPUT, 0, PDF_INPUT)
                         + ModelCatalog.cost(SONNET, PDF_INPUT + 300, MAX_TOKENS, 0, PDF_INPUT))

    def test_gate_no_stops_before_the_next_call_with_the_usage_so_far(self):
        asked = []

        def gate(request, spent, remaining):
            asked.append((spent.calls, remaining))
            return False

        with self.assertRaises(TranscriptionStoppedError) as cm:
            self.ranged([part_message(1, 7, first_call=True)], gate=gate).transcribe(self.request())
        self.assertEqual(len(self.client.calls), 1)
        self.assertEqual(asked, [(1, (PageRange(8, 14), PageRange(15, 21)))])
        self.assertEqual((cm.exception.usage.calls, cm.exception.usage.cache_write_long_tokens), (1, PDF_INPUT))

    def test_gate_yes_goes_on(self):
        gate = mock.Mock(return_value=True)
        outcomes = [part_message(1, 7, first_call=True), part_message(8, 14), part_message(15, 21)]
        self.assertEqual(self.ranged(outcomes, gate=gate).transcribe(self.request()).usage.calls, 3)
        self.assertEqual(gate.call_count, 2)

    def test_a_retry_repeats_only_the_failed_range(self):
        overloaded = status_error(anthropic.InternalServerError, 529, "Overloaded")
        outcomes = [part_message(1, 7, first_call=True), overloaded, part_message(8, 14), part_message(15, 21)]
        retrying = RetryingTranscriber(self.claude(outcomes), sleep=lambda _: None, clock=lambda: 0.0, rand=lambda: 0.0)
        ranged = RangedTranscriber(retrying, MAX_TOKENS)
        self.assertEqual((ranged.source, ranged.model), ("api", SONNET))
        result = ranged.transcribe(self.request())
        self.assertEqual(len(self.client.calls), 4)
        self.assertEqual([self.user_text(i).count("Seiten 8 bis 14") for i in range(4)], [0, 1, 1, 0])
        self.assertEqual((retrying.retries, result.usage.calls), (1, 3))       # the 529 was not billed

    def test_merged_text_missing_a_page_is_incomplete_with_all_usage(self):
        claude = self.claude([part_message(1, 7), part_message(8, 14), part_message(15, 21)])
        results = [claude.transcribe(self.request(page_range=r))
                   for r in (PageRange(1, 7), PageRange(8, 14), PageRange(15, 21))]
        results[1] = dataclasses.replace(results[1], text="<!-- Seite 8 -->\n\nnur eine\n")    # an inner that lies
        inner = mock.Mock(source="api", model=SONNET)
        inner.transcribe.side_effect = results
        with self.assertRaises(TranscriptionIncompleteError) as cm:
            RangedTranscriber(inner, MAX_TOKENS).transcribe(self.request())
        self.assertIn("9, 10, 11, 12, 13, 14 von 21", str(cm.exception))
        self.assertEqual(cm.exception.usage.calls, 3)


class UsageTest(RangeCase):
    def test_fallback_attempts_of_one_call_are_priced_per_model_and_count_as_one_call(self):
        attempts = [SimpleNamespace(type="message", model=SONNET, input_tokens=5000, output_tokens=0,
                                    cache_creation_input_tokens=0, cache_read_input_tokens=0, cache_creation=None),
                    SimpleNamespace(type="fallback_message", model="claude-opus-4-8", input_tokens=5000,
                                    output_tokens=2000, cache_creation_input_tokens=0, cache_read_input_tokens=0,
                                    cache_creation=None)]
        result = self.claude(message(pages_answer(1, 2), model="claude-opus-4-8", iterations=attempts)).transcribe(
            self.request(self.short))
        usage = result.usage
        self.assertEqual((usage.calls, len(usage.parts), usage.model), (1, 2, f"{SONNET}+claude-opus-4-8"))
        self.assertEqual(usage.cost(), ModelCatalog.cost(SONNET, 5000, 0) + ModelCatalog.cost("claude-opus-4-8", 5000, 2000))

    def test_one_hour_writes_cost_twice_the_input_and_the_estimate_matches_the_measured_parts(self):
        million = 1_000_000
        self.assertEqual(ModelCatalog.cost(SONNET, million, 0, million, 0, million), Decimal("4"))   # 2 x 2.00
        self.assertEqual(ModelCatalog.cost(SONNET, million, 0, million, 0, 0), Decimal("2.5"))       # 1.25 x 2.00
        parts = [TranscriptionUsage(SONNET, PDF_INPUT, 7000, PDF_INPUT, 0, PDF_INPUT)] + \
                [TranscriptionUsage(SONNET, PDF_INPUT, 7000, 0, PDF_INPUT) for _ in range(2)]
        total = TranscriptionUsage.total(parts)
        self.assertEqual((total.calls, total.model), (3, SONNET))
        self.assertEqual(total.cost(), ModelCatalog.ranged_cost(SONNET, PDF_INPUT, 21000, 3))
        self.assertEqual(TranscriptionUsage.total([total, parts[0]]).calls, 4)
