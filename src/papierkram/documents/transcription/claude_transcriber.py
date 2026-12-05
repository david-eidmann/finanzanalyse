"""Transcription through the Claude API: one streamed Messages call per file.

Following the claude-api skill: official SDK, the client injected (TranscriberFactory builds it
with api_key= from ApiKeySource; tests pass a fake), the PDF as a base64 document block and
JPG/PNG as a base64 image block before the text, structured output via output_config.format,
streaming with get_final_message() (large max_tokens), adaptive thinking (the model default) at an
explicit effort, the server-side refusal fallback ("default" routing, beta), and stop_reason
checked before anything is read: 'refusal' -> TranscriptionRefusedError, 'max_tokens' ->
TranscriptionTruncatedError (with the limit of the call) - a half transcript is never returned. A file
whose transcript is estimated not to fit into max_tokens is refused before the call (OutputLimit).

Output budget: a dense 10-page PDF is ~30k characters, ~10-12k tokens of German text plus
Markdown table syntax, plus metadata and thinking. 64000 tokens (the skill's streaming default,
half the 128k model maximum) leaves several times that; only tokens actually produced are billed.

Every SDK and transport error (also a connection lost while the stream is read) becomes an
ApiCallError whose text went through SecretScrubber. It is raised after the except block has ended,
so neither __cause__ nor __context__ holds the SDK exception (whose request headers carry the key).

A call that was made is billed even when its answer is not used: refusal, max_tokens, an unusable
answer and a transcript with missing pages raise a TranscriptionError carrying the usage. The page
markers of the transcript are checked against the page count known locally (PageMarkers).

A call for a page range (request.page_range, set by RangedTranscriber for a long document): the
whole PDF is the document block, the user text names the range, the output check is the range's
(OutputLimit.check_range), the markers carry the page numbers of the whole document and every page
of the range must be there - pages outside it are cut off (logged), the part that owns them writes
them. Only such a call caches with the 1-hour TTL, on the system block AND the document block (the
calls of one document start minutes apart, each generation counts against the TTL; a longer TTL
must come before a shorter one, so both carry it; 2 of the 4 breakpoints). A call without a range
sends exactly today's request.

A locally unreadable PDF (request.local_unreadable) with no page count is never opened again here:
only the size limit applies and the transcript must have the markers 1..k without a gap (seiten = k).

A header-only call (request.extracted set - a text extracted locally, HeaderPrompt): the same client
path and conventions, but the user content is ONE text block with the (cut) extracted text, the schema
has no `transkript`, max_tokens is HeaderPrompt.MAX_TOKENS; no DocumentLimits, OutputLimit or page
check. The result's text is the whole extracted text with its notes in front (LocalTextNotes), seiten
None, prompt_version HeaderPrompt.VERSION; usage and paid failures as for every call. The bytes of an
EXTRACTED file are never sent: such a request without extracted text raises before anything is built.

A name classification call (classify_names, NameQuestion/NamePrompt): the same client path, error
translation, refusal fallback and usage; ONE text block of excerpts (never a document), json-schema
answer, effort NamePrompt.EFFORT, max_tokens NamePrompt.MAX_TOKENS; an answer that is not the schema is
an InvalidTranscriptionResponseError carrying the usage. Nothing of the question is logged.

Pseudonymised (documents/pseudonym, Pseudonymiser): the text-only calls of this class - the header-only call,
the transcription of a .txt file (its text block), the name classification, pseudonymised_call (the
classification backfill) - mask every text block of the
request in ONE per-call session (the system text - the program's own, it names Gunnar - with the listed
terms only, so its example numbers stay) before it is sent, with the
placeholder note in front of the user text; the answer's JSON is mapped back (reveal_json) before it is
parsed, so nothing stored holds a placeholder. A pseudonymiser that cannot run raises PseudonymError before
the call (nothing sent); an answer with a placeholder the call never sent raises PseudonymAnswerError with the
usage (paid failure); a protected term the answer names but the call did not send is stored and its kind put
into the result's `pseudonym_unsent` (a notice of the run). The result's `pseudonymised` is the number
of replacements (None for a PDF or image call, which is never masked). structured_call itself masks nothing:
it is the seam of the scan calls - the page calls (images, never masked) and the grouping of 'scan lauf',
whose text-only calls are masked before they reach it (documents/scan/grouping/grouping_call.py, with the
same Pseudonymiser.mask_request).

Batch (documents/batch): every paid call of this class goes through _call. With a BatchGate put in front
(defer_to), _call asks it first: a fetched answer comes back as a BatchMessage and is evaluated by the
unchanged code (stop_reason, parse, usage at the batch price), a request in an open batch or queued for the
next submit raises BatchPendingError (nothing sent), BatchGate.DIRECT sends as today. All gates (masking,
refusals of files) lie before _call, so the batch path never sends what the direct one would not. Without a
gate not a byte of a request changes. The identity of a call on the batch path is a BatchSlot: request.batch_slot
for transcribe (a masked text call adds the fingerprint of its placeholder table, PseudonymSession.fingerprint),
the slot argument of structured_call; without one the gate keys the call by its parameters. batch_slot(request):
the slot of a header-only call, masked exactly as the call masks it, before the call; batch_api(): the
MessageBatchApi on this client and error translation (the batch package is imported lazily - it imports this
package's errors)."""
from __future__ import annotations

import base64
import copy
import dataclasses
import logging

from ..localtext.local_text_notes import LocalTextNotes
from ..pseudonym.pseudonym_error import PseudonymError
from ..pseudonym.pseudonym_session import PseudonymSession
from ..pseudonym.pseudonymiser import Pseudonymiser
from .document_limits import DocumentLimits
from .document_media_type import DocumentMediaType
from .errors import (ApiAuthenticationError, ApiCallError, InvalidTranscriptionResponseError, TranscriptionError,
                     TranscriptionIncompleteError, TranscriptionRefusedError, TranscriptionTruncatedError)
from .header_prompt import HeaderPrompt
from .local_text_extractor import LocalTextExtractor
from .model_catalog import ModelCatalog
from .name_prompt import NamePrompt
from .name_question import NameQuestion
from .name_verdict import NameVerdict
from .output_limit import OutputLimit
from .page_markers import PageMarkers
from .secret_scrubber import SecretScrubber
from .transcriber import Transcriber
from .transcription_prompt import TranscriptionPrompt
from .transcription_request import TranscriptionRequest
from .transcription_response_parser import TranscriptionResponseParser
from .transcription_result import TranscriptionResult
from .transcription_usage import TranscriptionUsage

log = logging.getLogger("papierkram.documents.transcription")


class ClaudeTranscriber(Transcriber):
    DEFAULT_MAX_TOKENS = 64_000
    MAX_TOKENS_LIMIT = 128_000           # model output maximum (Sonnet 5.5 / Opus 5.5)
    EFFORT = "medium"                     # transcription is reading, not reasoning; tune in the trial
    FALLBACK_BETA = "server-side-fallback-2026-07-01"
    RANGE_CACHE_TTL = "1h"                # cache_control ttl of a page-range call (system + document block)
    INCOMPLETE_ADVICE = ("nichts gespeichert, die Datei bleibt liegen; erneut versuchen, bei schwierigen Vorlagen "
                         f"mit --modell {ModelCatalog.SELECTABLE[-1]}")
    TRUNCATED_ADVICE = (f"[dokumente] max_output_tokens erhöhen (höchstens {MAX_TOKENS_LIMIT}) oder das Dokument "
                        "teilen")
    HEADER_TRUNCATED_ADVICE = (f"erneut versuchen, bei schwierigen Vorlagen mit --modell {ModelCatalog.SELECTABLE[-1]}, "
                               "oder mit --lokal ablegen")

    def __init__(self, client, model: str, max_tokens: int = DEFAULT_MAX_TOKENS,
                 scrubber: SecretScrubber | None = None, extractor: LocalTextExtractor | None = None,
                 refusal_fallback: bool = True, key_location: str = "CLAUDE_API_KEY",
                 pseudonymiser: Pseudonymiser | None = None):
        self._client = client
        self._pseudonymiser = pseudonymiser or Pseudonymiser()      # patterns only without a term list
        self._key_location = key_location          # where the key is expected, for a 401/403 - never the key
        self._model = model
        self.max_tokens = max_tokens
        self._scrubber = scrubber or SecretScrubber()
        self._extractor = extractor or LocalTextExtractor()
        self.refusal_fallback = refusal_fallback
        self._gate = None           # a BatchGate (defer_to), None: every call direct

    @property
    def source(self) -> str:
        return "api"

    @property
    def model(self) -> str:
        return self._model

    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        if request.header_only:
            return self._header_only(request)
        self._refuse_extracted(request)
        name = request.file_name
        model = request.model or self._model
        pages = self._pages(request)
        DocumentLimits.check(request.path, request.media_type, pages)
        part = request.page_range
        if part is None:      # never pay for a cut-off answer
            OutputLimit.check(name, pages, request.local_text, self.max_tokens)
        else:
            OutputLimit.check_range(name, part, pages, request.local_text, self.max_tokens)
        prompt = TranscriptionPrompt(request.known_tags, request.classification)
        params = self.build_params(request, prompt, model, pages)
        session = self._pseudonymised(name, params) if request.media_type == DocumentMediaType.TEXT else None
        slot = self._slot(request, session)
        log.info("%s: transcribing with %s (%s pages%s)", name, model, pages if pages is not None else "?",
                 f", {part.label()}" if part is not None else "")

        def parse(answer: str, answered_by: str, usage: TranscriptionUsage) -> TranscriptionResult:
            if session is not None:
                answer = session.reveal_json(answer)
            result = TranscriptionResponseParser(name, request.classification).parse(
                answer, seiten=pages, quelle=self.source, modell=answered_by,
                prompt_version=TranscriptionPrompt.VERSION, input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens)
            if session is not None:
                result = dataclasses.replace(result, pseudonymised=session.replacements,
                                             pseudonym_unsent=tuple(session.unsent))
            return self._checked_pages(name, result, request, pages)

        return self._answered(request, params, model, parse, self.max_tokens, self.TRUNCATED_ADVICE, slot)

    def _header_only(self, request: TranscriptionRequest) -> TranscriptionResult:
        """one call on the locally extracted text that fills only the header (HeaderPrompt); the
        transcript is that text with its notes. Nothing of the file is sent, no page or output check
        of a transcript applies"""
        name, extracted = request.file_name, request.extracted
        model, params, session = self._header_call(request)
        log.info("%s: header only with %s (%d of %d characters of the local text)", name, model,
                 HeaderPrompt.sent_chars(extracted), extracted.total_chars)
        text = LocalTextNotes.body(HeaderPrompt.notes(extracted), extracted.text)

        def parse(answer: str, answered_by: str, usage: TranscriptionUsage) -> TranscriptionResult:
            result = TranscriptionResponseParser(name, request.classification).parse_header(
                session.reveal_json(answer), text=text, seiten=None, quelle=self.source, modell=answered_by,
                prompt_version=HeaderPrompt.VERSION, input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens)
            return dataclasses.replace(result, pseudonymised=session.replacements,
                                       pseudonym_unsent=tuple(session.unsent))

        return self._answered(request, params, model, parse, HeaderPrompt.MAX_TOKENS, self.HEADER_TRUNCATED_ADVICE,
                              self._slot(request, session))

    def _header_call(self, request: TranscriptionRequest) -> tuple[str, dict, PseudonymSession]:
        """(model, masked params, pseudonym session) of a header-only call - the call and its batch_slot"""
        model = request.model or self._model
        params = self.build_header_params(request, HeaderPrompt(request.known_tags, request.classification), model)
        return model, params, self._pseudonymised(request.file_name, params)

    def batch_slot(self, request: TranscriptionRequest):
        """the BatchSlot of a header-only call, built and masked exactly as the call masks it: request.batch_slot
        with the fingerprint of the masking, or (without one) the slot of its parameters; other requests have
        none here (ValueError)"""
        if not request.header_only:
            raise ValueError(f"{request.file_name}: batch_slot only for a header-only call")
        from ..batch.batch_slot import BatchSlot

        _, params, session = self._header_call(request)
        return self._slot(request, session) or BatchSlot.of_params(params)

    @staticmethod
    def _slot(request: TranscriptionRequest, session: PseudonymSession | None):
        """request.batch_slot, guarded by the fingerprint of a masked call; None without one"""
        slot = request.batch_slot
        if slot is None or session is None:
            return slot
        return slot.with_guard(session.fingerprint())

    def defer_to(self, gate) -> None:
        """put a BatchGate in front of every call (None: every call direct again)"""
        self._gate = gate

    def batch_api(self):
        """the MessageBatchApi on this client, with this transcriber's error translation and scrubber"""
        from ..batch.message_batch_api import MessageBatchApi

        return MessageBatchApi(self._client, self.guarded, self._scrubber.scrub)

    def classify_names(self, question: NameQuestion) -> NameVerdict:
        name = question.label
        params = self.build_name_params(question, self._model)
        session = self._pseudonymised(name, params)

        def parse(answer: str, answered_by: str, usage: TranscriptionUsage):
            try:
                return NamePrompt.parse(session.reveal_json(answer))
            except (ValueError, TypeError) as e:
                raise InvalidTranscriptionResponseError(f"{name}: Einordnung unbrauchbar ({e})") from None

        (verdict, first_name), _, usage = self.structured_call(
            name, params, NamePrompt.MAX_TOKENS, "Gespräch bleibt lokal", parse)
        return NameVerdict(verdict, first_name, usage)

    def pseudonymised_call(self, name: str, params: dict, max_tokens: int, truncated_advice: str, parse):
        """structured_call for a request of text blocks only, pseudonymised like every text call: the blocks are
        masked in one session, the answer mapped back before parse(answer, answered_by, usage) - the seam of
        'dokumente einstufen' (ClassificationBackfill). The caller's params stay unmasked (a copy is masked):
        a retry of the same params masks the original again instead of masking a masked text twice"""
        params = copy.deepcopy(params)
        session = self._pseudonymised(name, params)
        return self.structured_call(name, params, max_tokens, truncated_advice,
                                    lambda answer, by, usage: parse(session.reveal_json(answer), by, usage))

    def structured_call(self, name: str, params: dict, max_tokens: int, truncated_advice: str, parse=None,
                        slot=None):
        """one streamed call with ready keyword arguments (json-schema output; the caller decides model, effort,
        refusal fallback) -> (parse(answer_text, answered_by, usage) or the answer text, answered_by, usage).
        Every SDK error is translated (ApiCallError, scrubbed); refusal, max_tokens, another stop reason, an
        answer without text and every TranscriptionError of parse carry the usage of the paid call. The shared
        seam of the name classification and the scan calls (documents/scan/ai/ScanModelClient, the grouping's
        ScanModelAdapter); it masks nothing itself. slot: the call's BatchSlot on the batch path (a masked caller
        guards it with its session's fingerprint); None: the gate keys it by its parameters."""
        model = params["model"]
        message = self._call(name, params, slot)
        answered_by = getattr(message, "model", None) or model
        usage = TranscriptionUsage.of_message(message, answered_by)
        log.info("%s: %s, %d input / %d output tokens", name, answered_by, usage.input_tokens, usage.output_tokens)
        try:
            answer = self._answer_text(name, message, max_tokens, truncated_advice)
            result = parse(answer, answered_by, usage) if parse is not None else answer
        except TranscriptionError as e:
            raise e.with_usage(usage)
        return result, answered_by, usage

    def build_name_params(self, question: NameQuestion, model: str) -> dict:
        """the keyword arguments of the name classification call (public for tests)"""
        params = {
            "model": model,
            "max_tokens": NamePrompt.MAX_TOKENS,
            "system": [{"type": "text", "text": NamePrompt.system_text()}],
            "messages": [{"role": "user", "content": [{"type": "text", "text": NamePrompt.user_text(question)}]}],
            "output_config": {"effort": NamePrompt.EFFORT,
                              "format": {"type": "json_schema", "schema": NamePrompt.schema()}},
        }
        return self._with_options(params)

    def _answered(self, request: TranscriptionRequest, params: dict, model: str, parse, max_tokens: int,
                  truncated_advice: str, slot=None) -> TranscriptionResult:
        """makes the call and turns its answer into the result: parse(answer, answered_by, usage); any
        TranscriptionError after the call carries the call's usage (a paid failure)"""
        name = request.file_name
        message = self._call(name, params, slot)
        answered_by = getattr(message, "model", None) or model
        if answered_by != model:
            log.info("%s: answered by the fallback model %s", name, answered_by)
        usage = TranscriptionUsage.of_message(message, answered_by)
        log.info("%s: %d input (cache write %d, cache read %d) / %d output tokens", name, usage.input_tokens,
                 usage.cache_write_tokens, usage.cache_read_tokens, usage.output_tokens)
        try:
            result = parse(self._answer_text(name, message, max_tokens, truncated_advice), answered_by, usage)
        except TranscriptionError as e:
            raise e.with_usage(usage)
        result = dataclasses.replace(result, cache_write_tokens=usage.cache_write_tokens,
                                     cache_read_tokens=usage.cache_read_tokens, usage_detail=usage)
        if result.datum is None and request.hints.date is not None:
            # the paper names no date: the hint (old file name, mail date, Gunnar) beats the intake date
            log.info("%s: no date on the paper - date from the hints", name)
            result = dataclasses.replace(result, datum=request.hints.date)
        return result

    # --- request ------------------------------------------------------------------------
    def build_params(self, request: TranscriptionRequest, prompt: TranscriptionPrompt, model: str,
                     pages: int | None) -> dict:
        """the keyword arguments of client.beta.messages.stream (public for tests)"""
        document = self._document_block(request)
        cache = {"type": "ephemeral"}
        if request.page_range is not None:      # the same prefix is read by the next part, minutes later
            cache = {"type": "ephemeral", "ttl": self.RANGE_CACHE_TTL}
            document["cache_control"] = dict(cache)
        content = [document, {"type": "text", "text": prompt.user_text(request, pages)}]
        params = {
            "model": model,
            "max_tokens": self.max_tokens,
            "system": [{"type": "text", "text": prompt.system_text(), "cache_control": cache}],
            "messages": [{"role": "user", "content": content}],
            "output_config": {"effort": self.EFFORT,
                              "format": {"type": "json_schema", "schema": prompt.schema()}},
        }
        return self._with_options(params)

    def build_header_params(self, request: TranscriptionRequest, prompt: HeaderPrompt, model: str) -> dict:
        """the keyword arguments of the header-only call (public for tests): the same shape as a
        transcript call - streamed, cached static system text, json-schema output, effort, fallback -
        with ONE text block as the whole user content and the small fixed output limit"""
        params = {
            "model": model,
            "max_tokens": HeaderPrompt.MAX_TOKENS,
            "system": [{"type": "text", "text": prompt.system_text(), "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": [{"type": "text", "text": prompt.user_text(request)}]}],
            "output_config": {"effort": self.EFFORT,
                              "format": {"type": "json_schema", "schema": prompt.schema()}},
        }
        return self._with_options(params)

    def _pseudonymised(self, name: str, params: dict) -> PseudonymSession:
        """masks every text block of a text-only request in place (one session for the call) and puts the
        placeholder note in front of the user text; a request with any other block is refused (fail closed:
        this is only called for text calls)"""
        system = list(params["system"])
        user = [b for m in params["messages"] for b in m["content"]]
        if any(b.get("type") != "text" for b in system + user):
            raise PseudonymError(f"{name}: interner Fehler - Pseudonymisierung nur für reine Textaufrufe; nichts "
                                 "gesendet")
        session, masked_system, masked_user = self._pseudonymiser.mask_request(
            name, tuple(b["text"] for b in system), tuple(b["text"] for b in user))
        for block, text in zip(system + user, masked_system + masked_user):
            block["text"] = text
        return session

    def _with_options(self, params: dict) -> dict:
        if self.refusal_fallback:
            params["betas"] = [self.FALLBACK_BETA]
            params["fallbacks"] = "default"
        return params

    @staticmethod
    def _refuse_extracted(request: TranscriptionRequest) -> None:
        """the bytes of an EXTRACTED file are never sent: without its extracted text there is no call"""
        if DocumentMediaType.is_extracted(request.media_type):
            raise TranscriptionError(f"{request.file_name}: lokal ausgelesener Dateityp ohne ausgelesenen Text - "
                                     "die Datei selbst geht nie an die API; nichts gesendet")

    def _document_block(self, request: TranscriptionRequest) -> dict:
        media_type = request.media_type
        self._refuse_extracted(request)
        if media_type == DocumentMediaType.TEXT:
            text = request.local_text
            if text is None:
                text, _ = self._extractor.extract(request.path)
            return {"type": "text", "text": f"Inhalt der Textdatei {request.file_name}:\n\n{text or ''}"}
        if DocumentMediaType.is_image(media_type):
            block_type = "image"
        elif media_type == DocumentMediaType.PDF:
            block_type = "document"
        else:       # fail closed: nothing else is ever sent as bytes
            raise TranscriptionError(f"{request.file_name}: Medientyp {media_type!r} wird nicht an die API "
                                     "gesendet - nichts gesendet")
        data = base64.standard_b64encode(request.path.read_bytes()).decode("ascii")
        return {"type": block_type, "source": {"type": "base64", "media_type": media_type, "data": data}}

    def _pages(self, request: TranscriptionRequest) -> int | None:
        if request.pages is not None:
            return request.pages
        if DocumentMediaType.is_extracted(request.media_type):
            return None
        if request.media_type == DocumentMediaType.PDF:
            if request.local_unreadable:        # the local reader failed already: pages unknown
                return None
            return self._extractor.page_count(request.path)
        if DocumentMediaType.is_image(request.media_type):
            return 1
        return None

    @classmethod
    def _checked_pages(cls, name: str, result: TranscriptionResult, request: TranscriptionRequest,
                       pages: int | None) -> TranscriptionResult:
        """the result whose markers cover every page it must have (TranscriptionIncompleteError
        otherwise): all pages; the pages of the range (outside ones cut off); or 1..k when the page
        count of a PDF is unknown (seiten = k)"""
        part = request.page_range
        if part is not None:
            cls._raise_missing(name, PageMarkers.missing_in(result.text, part), pages, f" ({part.label()})")
            outside = PageMarkers.outside(result.text, part)
            if outside:
                log.info("%s: the answer for %s also wrote page(s) %s - cut off", name, part.label(),
                         ", ".join(map(str, outside)))
                result = dataclasses.replace(result, text=PageMarkers.within(result.text, part))
            return result
        if pages is None and request.media_type == DocumentMediaType.PDF:
            found = PageMarkers.contiguous(result.text)
            if found is None:
                raise TranscriptionIncompleteError(
                    f"{name}: Abschrift unvollständig oder ohne lückenlose Seitenmarker (Seitenzahl lokal "
                    f"unbekannt, gefunden: {sorted(PageMarkers.found(result.text)) or 'keine'}) - "
                    f"{cls.INCOMPLETE_ADVICE}")
            return dataclasses.replace(result, seiten=found)
        if pages:
            cls._raise_missing(name, PageMarkers.missing(result.text, pages), pages, "")
        return result

    @classmethod
    def _raise_missing(cls, name: str, missing: list[int], pages: int, where: str) -> None:
        if missing:
            raise TranscriptionIncompleteError(
                f"{name}: Abschrift unvollständig{where}: Seite(n) {', '.join(map(str, missing))} von {pages} "
                f"fehlen - {cls.INCOMPLETE_ADVICE}")

    # --- call ---------------------------------------------------------------------------
    def _call(self, name: str, params: dict, slot=None):
        if self._gate is not None:
            answer = self._gate.answer(name, params, slot)    # BatchPendingError: nothing sent
            if answer is not self._gate.DIRECT:
                return answer
        return self.guarded(name, params["model"], lambda: self._streamed(params))

    def _streamed(self, params: dict):
        with self._client.beta.messages.stream(**params) as stream:
            return stream.get_final_message()

    def guarded(self, name: str, model: str, operation):
        """operation() with every SDK and transport error translated into an ApiCallError (scrubbed); model:
        the model of the call for the text of a 404 ('' for a batch operation)"""
        import anthropic  # loaded only for an API transcription
        import httpx2

        try:
            return operation()
        except anthropic.AnthropicError as e:
            error = self._translate(name, model, e)
        except httpx2.TransportError as e:   # the connection lost while the stream is read
            error = self._connection_error(name, e)
        raise error      # outside the except blocks: no SDK exception on __context__

    def _translate(self, name: str, model: str, e) -> ApiCallError:
        import anthropic

        if isinstance(e, anthropic.AuthenticationError):
            return self._auth_error(name, "lehnt den Schlüssel ab", 401)
        if isinstance(e, anthropic.PermissionDeniedError):
            return self._auth_error(name, "verweigert mit diesem Schlüssel den Zugriff", 403)
        if isinstance(e, anthropic.NotFoundError):
            what = f"Modell {model!r} oder Endpunkt unbekannt" if model else "Batch oder Endpunkt unbekannt"
            return self._api_error(name, what, e, retryable=False)
        if isinstance(e, anthropic.RateLimitError):
            return self._api_error(name, "Ratenlimit erreicht - später erneut versuchen", e, retryable=True)
        if isinstance(e, anthropic.BadRequestError):
            return self._api_error(name, "Anfrage abgelehnt", e, retryable=False)
        if isinstance(e, anthropic.APIStatusError):
            retryable = e.status_code >= 500
            return self._api_error(name, "Serverfehler - später erneut versuchen" if retryable else "API-Fehler",
                                   e, retryable=retryable)
        if isinstance(e, anthropic.APIConnectionError):    # includes APITimeoutError
            return self._connection_error(name, e)
        # APIResponseValidationError, an error event in the stream, anything else of the SDK
        return self._api_error(name, f"Antwort der API unbrauchbar oder abgebrochen ({type(e).__name__}) - "
                               "später erneut versuchen", e, retryable=True)

    def _auth_error(self, name: str, what: str, status: int) -> ApiAuthenticationError:
        """no detail of the SDK in the text: only where the key is expected, never the key"""
        text = (f"{name}: die API {what} ({status}) - Lauf abgebrochen, kein weiterer Aufruf; der Schlüssel "
                f"wird erwartet als {self._key_location}")
        log.warning("%s", text)
        return ApiAuthenticationError(text, status=status)

    def _connection_error(self, name: str, e) -> ApiCallError:
        text = self._scrubber.scrub(f"{name}: keine Verbindung zur API ({type(e).__name__}) - Netz prüfen, "
                                    "später erneut versuchen")
        log.warning("%s", text)
        return ApiCallError(text, retryable=True)

    def _api_error(self, name: str, what: str, error, retryable: bool) -> ApiCallError:
        status = getattr(error, "status_code", None)
        detail = getattr(error, "message", None) or str(error)
        text = self._scrubber.scrub(f"{name}: {what} ({status}): {detail}")
        log.warning("%s", text)
        return ApiCallError(text, status=status, retryable=retryable)

    # --- answer -------------------------------------------------------------------------
    def _answer_text(self, name: str, message, max_tokens: int, truncated_advice: str) -> str:
        reason = message.stop_reason
        if reason == "refusal":
            details = getattr(message, "stop_details", None)
            category = getattr(details, "category", None) if details is not None else None
            raise TranscriptionRefusedError(
                f"{name}: das Modell hat die Transkription abgelehnt"
                + (f" (Kategorie {category})" if category else "")
                + " - Datei bleibt im Eingang; ggf. mit --modell claude-opus-5-5 oder --lokal ablegen")
        if reason == "max_tokens":
            raise TranscriptionTruncatedError(
                f"{name}: die Antwort hat die Grenze von {max_tokens} Ausgabe-Tokens erreicht und wäre "
                f"unvollständig - nichts gespeichert; {truncated_advice}", max_tokens=max_tokens)
        if reason != "end_turn":
            raise InvalidTranscriptionResponseError(f"{name}: unerwarteter Abschluss der Antwort ({reason})")
        blocks = list(message.content)
        last_fallback = max((i for i, b in enumerate(blocks) if b.type == "fallback"), default=-1)
        # text before a fallback block belongs to the model that declined mid-stream
        texts = [b.text for b in blocks[last_fallback + 1:] if b.type == "text"]
        if not texts:
            raise InvalidTranscriptionResponseError(f"{name}: die Antwort enthält keinen Text")
        return "".join(texts)

    def __repr__(self) -> str:
        return f"ClaudeTranscriber({self._model!r}, max_tokens={self.max_tokens})"
