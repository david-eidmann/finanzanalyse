"""Will the transcript of a file fit into one answer? Checked locally before a call is paid (review M2):
one API call returns at most max_tokens output tokens; a longer transcript ends with stop_reason
'max_tokens', is billed in full and thrown away.

Estimate of the output tokens: the larger of
- pages x TOKENS_PER_PAGE (the trial measured 1,420 to 1,568 output tokens per page; with a margin) and
- characters of the local text layer / CHARS_PER_TOKEN (dense pages, a .txt without pages),
plus RESERVE for the metadata of the answer and the thinking. Above max_tokens: DocumentTooLongError
("zu lang für einen Aufruf"), nothing is sent - unless the document goes in page ranges (PageRanges,
RangedTranscriber): then each part is checked on its own (check_range), page by page: a page needs
the larger of TOKENS_PER_PAGE and its own characters / CHARS_PER_TOKEN (page_needs).

Only for a call that writes a transcript: a header-only call on a locally extracted text (EXTRACTED
types, TranscriptionRequest.extracted) writes no transcript and has its own fixed limit
(HeaderPrompt.MAX_TOKENS) - it is never checked here and never 'zu lang'."""
from __future__ import annotations

import math

from .errors import DocumentTooLongError
from .page_markers import PageMarkers
from .page_range import PageRange


class OutputLimit:
    TOKENS_PER_PAGE = 1600
    CHARS_PER_TOKEN = 3
    RESERVE = 4000
    LABEL = "zu lang für einen Aufruf"

    @classmethod
    def estimate(cls, pages: int | None, local_text: str | None) -> int:
        by_pages = max(1, pages or 0) * cls.TOKENS_PER_PAGE
        by_text = math.ceil(len(local_text or "") / cls.CHARS_PER_TOKEN)
        return max(by_pages, by_text) + cls.RESERVE

    @classmethod
    def page_needs(cls, pages: int, local_text: str | None) -> list[int]:
        """estimated output tokens of each page 1..pages (without the RESERVE of the call)"""
        return [max(cls.TOKENS_PER_PAGE, math.ceil(n / cls.CHARS_PER_TOKEN))
                for n in PageMarkers.page_lengths(local_text, pages)]

    @classmethod
    def range_estimate(cls, page_range: PageRange, pages: int, local_text: str | None) -> int:
        needs = cls.page_needs(pages, local_text)
        return sum(needs[page_range.first - 1:page_range.last]) + cls.RESERVE

    @classmethod
    def check(cls, name: str, pages: int | None, local_text: str | None, max_tokens: int) -> None:
        cls._raise_above(name, cls.estimate(pages, local_text), max_tokens, f" für {pages} Seiten" if pages else "")

    @classmethod
    def check_range(cls, name: str, page_range: PageRange, pages: int, local_text: str | None,
                    max_tokens: int) -> None:
        needed = cls.range_estimate(page_range, pages, local_text)
        cls._raise_above(name, needed, max_tokens, f" für {page_range.label()} von {pages}")

    @classmethod
    def _raise_above(cls, name: str, needed: int, max_tokens: int, what: str) -> None:
        if needed > max_tokens:
            raise DocumentTooLongError(
                f"{name}: {cls.LABEL} - geschätzt {needed} Ausgabe-Tokens{what}, eine Antwort hat höchstens "
                f"{max_tokens}; nichts gesendet (PDF teilen, mit --lokal ablegen oder [dokumente] "
                "max_output_tokens erhöhen, höchstens 128000)")
