"""The one class that talks to the Message Batches API (client.messages.batches of the official SDK).

wire_params: the batch form of a request - a copy without the transport options betas/fallbacks (the
non-beta batch endpoint has no betas, a fallback in a batch request makes it 'errored'); stream, speed and a
max_tokens below 1 are not allowed in a batch (BatchError); the copy shares the strings (a deep copy never
duplicates the base64 image data - Python strings are immutable and copied by reference). chunks: requests
split by serialized size (CHUNK_BYTES) and count (CHUNK_REQUESTS), well below the API limits MAX_BYTES / MAX_REQUESTS.

create runs on a client without SDK retries (with_options(max_retries=0)): a repeated create would be a second
paid batch - an unclear failure is resolved by the next run (BatchDesk.refresh) instead of sending again.
since(when): the account's batches created from `when` on, newest first, paging through the whole list (the
search for the batch of an unclear submit decides only by custom_id).

Every SDK call runs through guarded(name, model, operation) - the error translation of ClaudeTranscriber
(ApiCallError, scrubbed, no SDK exception on __context__) - also every step of iterating the results. The
answer of a succeeded request becomes a plain dict (to_dict / model_dump of the SDK model; a test fake may give
a dict), an error's kind and text go through scrub."""
from __future__ import annotations

import copy
import datetime as dt
import json
from typing import Callable, Iterator

from .batch_error import BatchError
from .batch_outcome import BatchOutcome
from .batch_request import BatchRequest
from .batch_snapshot import BatchSnapshot


class MessageBatchApi:
    MAX_BYTES = 256 * 1024 * 1024
    MAX_REQUESTS = 100_000
    CHUNK_BYTES = 32 * 1024 * 1024
    CHUNK_REQUESTS = 1000
    LIST_PAGE = 100
    CREATE_TIMEOUT = 1800
    TRANSPORT = ("betas", "fallbacks")
    NOT_ALLOWED = ("stream", "speed")
    COUNTS = ("processing", "succeeded", "errored", "canceled", "expired")
    NAME = "Batch-API"
    _END = object()

    def __init__(self, sdk_client, guarded: Callable, scrub: Callable[[str], str] = str):
        """guarded(name, model, operation) -> operation() with the SDK errors translated
        (ClaudeTranscriber.guarded); scrub: removes the key from a text (SecretScrubber.scrub)"""
        self._sdk = sdk_client
        self._guarded = guarded
        self._scrub = scrub

    # --- requests -------------------------------------------------------------------------------------
    @classmethod
    def wire_params(cls, params: dict) -> dict:
        bad = [k for k in cls.NOT_ALLOWED if k in params]
        if bad:
            raise BatchError(f"Batch-Anfrage mit {', '.join(bad)} - in der Batch-API nicht erlaubt; nichts vorgemerkt")
        max_tokens = params.get("max_tokens")
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
            raise BatchError(f"Batch-Anfrage mit max_tokens {max_tokens!r} - mindestens 1 nötig; nichts vorgemerkt")
        return {k: copy.deepcopy(v) for k, v in params.items() if k not in cls.TRANSPORT}

    @staticmethod
    def size(request: BatchRequest) -> int:
        """bytes of the request as it goes over the wire (JSON, UTF-8; the key stands in for the custom_id - both
        are 64 characters)"""
        return len(json.dumps({"custom_id": request.key, "params": request.params},
                              ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    @classmethod
    def chunks(cls, requests) -> list[list[BatchRequest]]:
        """the requests in parts of at most CHUNK_REQUESTS and CHUNK_BYTES (a single larger request is a part of
        its own; one over MAX_BYTES is a BatchError)"""
        parts: list[list[BatchRequest]] = []
        current: list[BatchRequest] = []
        size = 0
        for request in requests:
            n = cls.size(request)
            if n > cls.MAX_BYTES:
                raise BatchError(f"Batch-Anfrage {request.key[:12]}: {n} Bytes, mehr als die Grenze der "
                                 f"Batch-API ({cls.MAX_BYTES}); nichts eingereicht")
            if current and (len(current) >= cls.CHUNK_REQUESTS or size + n > cls.CHUNK_BYTES):
                parts.append(current)
                current, size = [], 0
            current.append(request)
            size += n
        if current:
            parts.append(current)
        return parts

    # --- calls ----------------------------------------------------------------------------------------
    def create(self, requests, wire_id: Callable[[str], str]) -> BatchSnapshot:
        """wire_id: key -> the custom_id the request carries in this batch (BatchEntry.wire_id)"""
        requests = list(requests)
        if not requests or len(requests) > self.MAX_REQUESTS:
            raise BatchError(f"Batch mit {len(requests)} Anfragen - 1 bis {self.MAX_REQUESTS} erlaubt")
        body = [{"custom_id": wire_id(r.key), "params": r.params} for r in requests]
        client = self._sdk.with_options(max_retries=0, timeout=self.CREATE_TIMEOUT)
        batch = self._guarded(f"{self.NAME} (einreichen)", "",
                              lambda: client.messages.batches.create(requests=body))
        return self.snapshot(batch)

    def retrieve(self, batch_id: str) -> BatchSnapshot:
        return self.snapshot(self._guarded(f"{self.NAME} ({batch_id})", "",
                                           lambda: self._sdk.messages.batches.retrieve(batch_id)))

    def results(self, batch_id: str) -> Iterator[BatchOutcome]:
        """the results of an ended batch, streamed (any order; matched only by custom_id)"""
        name = f"{self.NAME} ({batch_id})"
        items = self._guarded(name, "", lambda: iter(self._sdk.messages.batches.results(batch_id)))
        while True:
            item = self._guarded(name, "", lambda: next(items, self._END))
            if item is self._END:
                return
            yield self.outcome(item)

    def since(self, when: dt.datetime) -> Iterator[BatchSnapshot]:
        """the batches created at or after `when` (aware), newest first; the SDK pages by itself, the walk stops at
        the first older one"""
        name = f"{self.NAME} (Liste)"
        items = self._guarded(name, "", lambda: iter(self._sdk.messages.batches.list(limit=self.LIST_PAGE)))
        while True:
            batch = self._guarded(name, "", lambda: next(items, self._END))
            if batch is self._END:
                return
            snapshot = self.snapshot(batch)
            if snapshot.created_at and self.instant(snapshot.created_at) < when:
                return
            yield snapshot

    def delete(self, batch_id: str) -> None:
        self._guarded(f"{self.NAME} ({batch_id})", "", lambda: self._sdk.messages.batches.delete(batch_id))

    def cancel(self, batch_id: str) -> BatchSnapshot:
        return self.snapshot(self._guarded(f"{self.NAME} ({batch_id})", "",
                                           lambda: self._sdk.messages.batches.cancel(batch_id)))

    # --- conversion -----------------------------------------------------------------------------------
    @classmethod
    def snapshot(cls, batch) -> BatchSnapshot:
        counts = getattr(batch, "request_counts", None)
        return BatchSnapshot(id=str(batch.id), status=str(batch.processing_status),
                             created_at=cls._iso(getattr(batch, "created_at", None)),
                             expires_at=cls._iso(getattr(batch, "expires_at", None)),
                             ended_at=cls._iso(getattr(batch, "ended_at", None)),
                             counts={k: int(cls._get(counts, k) or 0) for k in cls.COUNTS},
                             has_results=bool(getattr(batch, "results_url", "-")))

    def outcome(self, item) -> BatchOutcome:
        result = item.result
        kind = str(result.type)
        if kind not in BatchOutcome.KINDS:
            raise BatchError(f"{self.NAME}: unbekannte Ergebnisart {kind!r} für {item.custom_id}")
        message = self._plain(result.message) if kind == BatchOutcome.SUCCEEDED else None
        error = self._error_text(getattr(result, "error", None)) if kind == "errored" else ""
        return BatchOutcome(str(item.custom_id), kind, message, error)

    def _error_text(self, error) -> str:
        inner = self._get(error, "error") or error
        kind = self._get(inner, "type") or "error"
        text = self._get(inner, "message") or ""
        return self._scrub(f"{kind}: {text}" if text else str(kind))

    @staticmethod
    def _plain(message) -> dict:
        if isinstance(message, dict):
            return copy.deepcopy(message)
        to_dict = getattr(message, "to_dict", None)
        if callable(to_dict):
            return to_dict(mode="json")
        return message.model_dump(mode="json")

    @staticmethod
    def _get(obj, key: str):
        if obj is None:
            return None
        return obj.get(key) if isinstance(obj, dict) else getattr(obj, key, None)

    @staticmethod
    def instant(text: str) -> dt.datetime:
        """an aware time from ISO text (a naive one is local time)"""
        value = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        return value.astimezone() if value.tzinfo is None else value

    @staticmethod
    def _iso(value) -> str:
        if value is None:
            return ""
        return value.isoformat() if isinstance(value, (dt.datetime, dt.date)) else str(value)
