"""A Transcriber that writes down a long PDF in page ranges: several calls, ONE result.

PageRanges.plan decides from the page count and the local text layer how many calls a PDF needs
(OutputLimit: up to 37 pages at 64000 output tokens fit into one answer). One range - a header-only
request (TranscriptionRequest.extracted), every file that is not a PDF, a PDF without a known page count, a request that already names a range - goes to
the inner transcriber unchanged: exactly today's single call. Otherwise the ranges run one after the
other through inner.transcribe(request with page_range) - sequentially, so every part after the first
reads the PDF from the cache the first one wrote (ClaudeTranscriber, 1-hour TTL).

Layering: inner is RetryingTranscriber(ClaudeTranscriber), so a retry repeats the one call that
failed, never the parts already paid.

gate(request, spent, remaining) -> bool is asked before every call after the first (spent: the usage
of the calls so far, remaining: the ranges still to call); False stops the document with
TranscriptionStoppedError. The gate is called from the worker thread that transcribes the document:
it must be thread-safe (the run budget is).

Merge: the texts of the parts in page order (each part writes the markers of the whole document),
the header fields (datum, absender, titel, ..., modell) from the first part - every call sees the
whole PDF and is told the fields describe all pages -, seiten = the page count, the tokens summed and
usage_detail = TranscriptionUsage.total of all calls (cost per model and cache price; calls = the
number of paid calls). The merged text must have every page 1..N.

Any failure - a part raises, the gate says no, a page is missing in the merged text - raises a
TranscriptionError carrying the usage of ALL calls made for the document so far (it is a paid
failure); nothing partial is ever returned. Stateless per call: one instance serves all workers."""
from __future__ import annotations

import dataclasses
import logging
from typing import Callable

from .document_media_type import DocumentMediaType
from .errors import TranscriptionError, TranscriptionIncompleteError, TranscriptionStoppedError
from .page_markers import PageMarkers
from .page_range import PageRange
from .page_ranges import PageRanges
from .transcriber import Transcriber
from .transcription_request import TranscriptionRequest
from .name_question import NameQuestion
from .name_verdict import NameVerdict
from .transcription_result import TranscriptionResult
from .transcription_usage import TranscriptionUsage

log = logging.getLogger("finanzanalyse.documents.transcription")

Gate = Callable[[TranscriptionRequest, TranscriptionUsage, tuple[PageRange, ...]], bool]


class RangedTranscriber(Transcriber):
    def __init__(self, inner: Transcriber, max_tokens: int, gate: Gate | None = None):
        self.inner = inner
        self.max_tokens = max_tokens
        self.gate = gate

    @property
    def source(self) -> str:
        return self.inner.source

    @property
    def model(self) -> str:
        return self.inner.model

    def classify_names(self, question: NameQuestion) -> NameVerdict:
        """one small call, never in ranges"""
        return self.inner.classify_names(question)

    def ranges(self, request: TranscriptionRequest) -> tuple[PageRange, ...]:
        """the ranges this transcriber would call; one range = one ordinary call. Raises
        DocumentTooLongError when a single page alone does not fit into a part (nothing sent). A
        header-only request (extracted text) is always one call."""
        if (request.header_only or request.media_type != DocumentMediaType.PDF or not request.pages
                or request.page_range is not None):
            return (PageRange(1, request.pages or 1),)
        return PageRanges.plan(request.file_name, request.pages, request.local_text, self.max_tokens)

    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        ranges = self.ranges(request)
        if len(ranges) == 1:
            return self.inner.transcribe(request)
        name, pages = request.file_name, request.pages
        log.info("%s: %d pages in %d calls (%s)", name, pages, len(ranges), ", ".join(r.label() for r in ranges))
        results: list[TranscriptionResult] = []
        for k, part in enumerate(ranges, start=1):
            if results and self.gate is not None and not self.gate(request, self._spent(results), ranges[k - 1:]):
                raise TranscriptionStoppedError(
                    f"{name}: nach {len(results)} von {len(ranges)} Teilaufrufen angehalten (Budget) - nichts "
                    "gespeichert, die bezahlten Teile sind verloren; mit höherem Budget erneut versuchen"
                ).with_usage(self._spent(results))
            try:
                results.append(self.inner.transcribe(dataclasses.replace(request, page_range=part)))
            except TranscriptionError as e:
                self._prefix(e, f"Teil {k}/{len(ranges)} ({part.label()}): ")
                raise e.with_usage(self._spent(results, e.usage))
            except Exception as e:      # noqa: BLE001 - after paid parts the cost must not get lost
                if not results:
                    raise
                raise TranscriptionError(
                    f"{name}: Teil {k}/{len(ranges)} ({part.label()}) gescheitert ({type(e).__name__}: {e}) - "
                    "nichts gespeichert").with_usage(self._spent(results)) from e
        return self._merged(name, pages, results)

    @staticmethod
    def _spent(results: list[TranscriptionResult], failed: TranscriptionUsage | None = None) -> TranscriptionUsage | None:
        usages = [r.usage for r in results] + ([failed] if failed is not None else [])
        return TranscriptionUsage.total(usages) if usages else None

    @staticmethod
    def _prefix(error: TranscriptionError, prefix: str) -> None:
        """names the part in the message of the error (its class and attributes stay)"""
        if error.args and isinstance(error.args[0], str):
            error.args = (prefix + error.args[0],) + error.args[1:]

    def _merged(self, name: str, pages: int, results: list[TranscriptionResult]) -> TranscriptionResult:
        usage = self._spent(results)
        text = "\n".join(r.text.rstrip("\n") for r in results) + "\n"
        missing = PageMarkers.missing(text, pages)
        if missing:      # a part checks its own range; this catches a plan or marker mix-up
            raise TranscriptionIncompleteError(
                f"{name}: Abschrift aus {len(results)} Teilen unvollständig: Seite(n) "
                f"{', '.join(map(str, missing))} von {pages} fehlen - nichts gespeichert").with_usage(usage)
        first = results[0]
        return dataclasses.replace(
            first, text=text, seiten=pages, input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
            cache_write_tokens=usage.cache_write_tokens, cache_read_tokens=usage.cache_read_tokens,
            usage_detail=usage)

    def __repr__(self) -> str:
        return f"RangedTranscriber({self.inner!r}, max_tokens={self.max_tokens})"
