"""One structured call of a scan stage: a JPEG of one page and/or a text -> the parsed JSON answer.

The call itself (streaming with get_final_message, SDK error translation and scrubbing, stop_reason checked
before anything is read, usage also on failures) is ClaudeTranscriber.structured_call - shared, not copied.
This class only builds the request: the static system text first with cache_control (identical for every
page), then the image, then the per-page text; output_config with effort and the json_schema; the
server-side refusal fallback only for models that have one (ModelCatalog.has_refusal_fallback - not Haiku
5.5); no thinking parameter (adaptive is the default of every scan model; a disabled thinking is a 400 on
Opus 5.5), no prefill, no tool_choice. Transient errors are retried (ScanCallRetry).

Batch (documents/batch): slot is the call's BatchSlot (what it asks for - stage and page, ReadingRun builds it);
the gate in front of the transcriber asks by it. Without a slot (and without a gate) the call is exactly as before.
A BatchPendingError (queued or waiting in a batch, nothing sent) passes through untouched.

Thread-safe: worker threads share one instance (the SDK client is thread-safe, ScanCallRetry is locked)."""
from __future__ import annotations

import base64
import json
import time

from ...transcription.claude_transcriber import ClaudeTranscriber
from ...transcription.errors import InvalidTranscriptionResponseError
from ...transcription.model_catalog import ModelCatalog
from .answer_schema_check import AnswerSchemaCheck
from .scan_answer import ScanAnswer
from .scan_call_retry import ScanCallRetry

TRUNCATED_ADVICE = "die Seite bleibt offen; ein späterer Lauf versucht es erneut"


class ScanModelClient:
    def __init__(self, transcriber: ClaudeTranscriber, retry: ScanCallRetry | None = None):
        self._transcriber = transcriber
        self._retry = retry if retry is not None else ScanCallRetry(transcriber)

    def call(self, name: str, model: str, system: str, schema: dict, effort: str, max_tokens: int,
             image_jpeg: bytes | None = None, text: str = "", images: tuple[bytes, ...] = (),
             slot=None) -> ScanAnswer:
        """name: the page reference for messages (never content); images: further JPEGs after image_jpeg (the
        tie-break sends a page in bands); slot: the BatchSlot of the call on the batch path; raises
        TranscriptionError (with usage when a paid call came back unusable), BatchPendingError (nothing sent) or
        ApiCallError/ApiAuthenticationError"""
        params = self.build_params(model, system, schema, effort, max_tokens, image_jpeg, text, images)

        def parse(answer: str, answered_by: str, usage):
            try:
                data = json.loads(answer)
            except ValueError as e:
                raise InvalidTranscriptionResponseError(f"{name}: Antwort ist kein JSON ({e})") from None
            problems = AnswerSchemaCheck.problems(data, schema)
            if problems:
                raise InvalidTranscriptionResponseError(f"{name}: Antwort passt nicht zum Schema: "
                                                        + "; ".join(problems[:5]))
            return data

        started = time.monotonic()
        data, answered_by, usage = self._retry.call(
            name, lambda: self._transcriber.structured_call(name, params, max_tokens, TRUNCATED_ADVICE, parse,
                                                            slot=slot))
        return ScanAnswer(data, answered_by, usage, round(time.monotonic() - started, 1))

    @staticmethod
    def build_params(model: str, system: str, schema: dict, effort: str, max_tokens: int,
                     image_jpeg: bytes | None, text: str, images: tuple[bytes, ...] = ()) -> dict:
        """the keyword arguments of client.beta.messages.stream (public for tests)"""
        content = []
        for jpeg in ([image_jpeg] if image_jpeg is not None else []) + list(images):
            content.append({"type": "image", "source": {
                "type": "base64", "media_type": "image/jpeg",
                "data": base64.standard_b64encode(jpeg).decode("ascii")}})
        if text:
            content.append({"type": "text", "text": text})
        if not content:
            raise ValueError("ScanModelClient: weder Bild noch Text")
        params = {
            "model": model,
            "max_tokens": max_tokens,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": content}],
            "output_config": {"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        }
        if ModelCatalog.has_refusal_fallback(model):
            params["betas"] = [ClaudeTranscriber.FALLBACK_BETA]
            params["fallbacks"] = "default"
        return params

    @property
    def retries(self) -> int:
        return self._retry.retries
