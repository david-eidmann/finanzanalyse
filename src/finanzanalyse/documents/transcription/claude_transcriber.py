"""Transcription through the Claude API: one streamed Messages call per file.

Following the claude-api skill: official SDK, the client injected (TranscriberFactory builds it
with api_key= from ApiKeySource; tests pass a fake), the PDF as a base64 document block and
JPG/PNG as a base64 image block before the text, structured output via output_config.format,
streaming with get_final_message() (large max_tokens), adaptive thinking (the model default) at an
explicit effort, the server-side refusal fallback ("default" routing, beta), and stop_reason
checked before anything is read: 'refusal' -> TranscriptionRefusedError, 'max_tokens' ->
TranscriptionTruncatedError - a half transcript is never returned.

Output budget: a dense 10-page PDF is ~30k characters, ~10-12k tokens of German text plus
Markdown table syntax, plus metadata and thinking. 64000 tokens (the skill's streaming default,
half the 128k model maximum) leaves several times that; only tokens actually produced are billed.

Every SDK error becomes an ApiCallError whose text went through SecretScrubber, raised 'from None'
so no SDK object (request, headers) travels along in a traceback or log."""
from __future__ import annotations

import base64
import dataclasses
import logging

from .document_limits import DocumentLimits
from .document_media_type import DocumentMediaType
from .errors import (ApiCallError, InvalidTranscriptionResponseError, TranscriptionRefusedError,
                     TranscriptionTruncatedError)
from .local_text_extractor import LocalTextExtractor
from .secret_scrubber import SecretScrubber
from .transcriber import Transcriber
from .transcription_prompt import TranscriptionPrompt
from .transcription_request import TranscriptionRequest
from .transcription_response_parser import TranscriptionResponseParser
from .transcription_result import TranscriptionResult

log = logging.getLogger("finanzanalyse.documents.transcription")


class ClaudeTranscriber(Transcriber):
    DEFAULT_MAX_TOKENS = 64_000
    MAX_TOKENS_LIMIT = 128_000           # model output maximum (Sonnet 5.5 / Opus 5.5)
    EFFORT = "medium"                     # transcription is reading, not reasoning; tune in the trial
    FALLBACK_BETA = "server-side-fallback-2026-07-01"

    def __init__(self, client, model: str, max_tokens: int = DEFAULT_MAX_TOKENS,
                 scrubber: SecretScrubber | None = None, extractor: LocalTextExtractor | None = None,
                 refusal_fallback: bool = True):
        self._client = client
        self._model = model
        self.max_tokens = max_tokens
        self._scrubber = scrubber or SecretScrubber()
        self._extractor = extractor or LocalTextExtractor()
        self.refusal_fallback = refusal_fallback

    @property
    def source(self) -> str:
        return "api"

    @property
    def model(self) -> str:
        return self._model

    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        name = request.file_name
        model = request.model or self._model
        pages = self._pages(request)
        DocumentLimits.check(request.path, request.media_type, pages)
        prompt = TranscriptionPrompt(request.known_tags)
        params = self.build_params(request, prompt, model, pages)
        log.info("%s: transcribing with %s (%s pages)", name, model, pages if pages is not None else "?")
        message = self._call(name, params)
        text = self._answer_text(name, message)
        usage = message.usage
        input_tokens = (usage.input_tokens + (getattr(usage, "cache_creation_input_tokens", None) or 0)
                        + (getattr(usage, "cache_read_input_tokens", None) or 0))
        answered_by = getattr(message, "model", None) or model
        if answered_by != model:
            log.info("%s: answered by the fallback model %s", name, answered_by)
        log.info("%s: %d input (cache write %d, cache read %d) / %d output tokens", name, input_tokens,
                 getattr(usage, "cache_creation_input_tokens", None) or 0,
                 getattr(usage, "cache_read_input_tokens", None) or 0, usage.output_tokens)
        result = TranscriptionResponseParser(name).parse(
            text, seiten=pages, quelle=self.source, modell=answered_by,
            prompt_version=TranscriptionPrompt.VERSION, input_tokens=input_tokens,
            output_tokens=usage.output_tokens)
        if result.datum is None and request.hints.date is not None:
            # the paper names no date: the hint (old file name, mail date, Gunnar) beats the intake date
            log.info("%s: no date on the paper - date from the hints", name)
            result = dataclasses.replace(result, datum=request.hints.date)
        return result

    # --- request ------------------------------------------------------------------------
    def build_params(self, request: TranscriptionRequest, prompt: TranscriptionPrompt, model: str,
                     pages: int | None) -> dict:
        """the keyword arguments of client.beta.messages.stream (public for tests)"""
        content = [self._document_block(request), {"type": "text", "text": prompt.user_text(request, pages)}]
        params = {
            "model": model,
            "max_tokens": self.max_tokens,
            "system": [{"type": "text", "text": prompt.system_text(), "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": content}],
            "output_config": {"effort": self.EFFORT,
                              "format": {"type": "json_schema", "schema": prompt.schema()}},
        }
        if self.refusal_fallback:
            params["betas"] = [self.FALLBACK_BETA]
            params["fallbacks"] = "default"
        return params

    def _document_block(self, request: TranscriptionRequest) -> dict:
        media_type = request.media_type
        if media_type == DocumentMediaType.TEXT:
            text = request.local_text
            if text is None:
                text, _ = self._extractor.extract(request.path)
            return {"type": "text", "text": f"Inhalt der Textdatei {request.file_name}:\n\n{text or ''}"}
        data = base64.standard_b64encode(request.path.read_bytes()).decode("ascii")
        block_type = "image" if DocumentMediaType.is_image(media_type) else "document"
        return {"type": block_type, "source": {"type": "base64", "media_type": media_type, "data": data}}

    def _pages(self, request: TranscriptionRequest) -> int | None:
        if request.pages is not None:
            return request.pages
        if request.media_type == DocumentMediaType.PDF:
            return self._extractor.page_count(request.path)
        if DocumentMediaType.is_image(request.media_type):
            return 1
        return None

    # --- call ---------------------------------------------------------------------------
    def _call(self, name: str, params: dict):
        import anthropic  # loaded only for an API transcription

        try:
            with self._client.beta.messages.stream(**params) as stream:
                return stream.get_final_message()
        except anthropic.AuthenticationError:
            raise ApiCallError(f"{name}: die API lehnt den Schlüssel ab (401) - CLAUDE_API_KEY prüfen",
                               status=401) from None
        except anthropic.PermissionDeniedError as e:
            raise self._api_error(name, "keine Berechtigung", e, retryable=False) from None
        except anthropic.NotFoundError as e:
            raise self._api_error(name, f"Modell {params['model']!r} oder Endpunkt unbekannt", e,
                                  retryable=False) from None
        except anthropic.RateLimitError as e:
            raise self._api_error(name, "Ratenlimit erreicht - später erneut versuchen", e,
                                  retryable=True) from None
        except anthropic.BadRequestError as e:
            raise self._api_error(name, "Anfrage abgelehnt", e, retryable=False) from None
        except anthropic.APIStatusError as e:
            retryable = e.status_code >= 500
            raise self._api_error(name, "Serverfehler - später erneut versuchen" if retryable
                                  else "API-Fehler", e, retryable=retryable) from None
        except anthropic.APIConnectionError as e:  # includes APITimeoutError
            raise ApiCallError(self._scrubber.scrub(
                f"{name}: keine Verbindung zur API ({type(e).__name__}) - Netz prüfen, später erneut versuchen"),
                retryable=True) from None

    def _api_error(self, name: str, what: str, error, retryable: bool) -> ApiCallError:
        status = getattr(error, "status_code", None)
        detail = getattr(error, "message", None) or str(error)
        text = self._scrubber.scrub(f"{name}: {what} ({status}): {detail}")
        log.warning("%s", text)
        return ApiCallError(text, status=status, retryable=retryable)

    # --- answer -------------------------------------------------------------------------
    def _answer_text(self, name: str, message) -> str:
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
                f"{name}: die Antwort hat die Grenze von {self.max_tokens} Ausgabe-Tokens erreicht und wäre "
                "unvollständig - nichts gespeichert; [dokumente] max_output_tokens erhöhen (höchstens "
                f"{self.MAX_TOKENS_LIMIT}) oder das Dokument teilen")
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
