"""How many API calls a PDF needs, and which pages each call writes down.

A document whose whole transcript fits into one answer (OutputLimit.estimate <= max_tokens: up to
37 pages at 64000 tokens) gets ONE range 1..N - exactly today's single call. A longer one is cut into
the fewest contiguous ranges whose estimated output (OutputLimit.page_needs: 1600 tokens a page,
more for a dense text layer, plus OutputLimit.RESERVE) stays within MARGIN of max_tokens - a part
that hits max_tokens is paid in full (the whole PDF as input plus the cut-off answer) and fails the
document. The ranges are then balanced: same number of calls, the largest part as small as possible.

At 64000 tokens: 0.8 x 64000 - 4000 = 47200 tokens a part = 29 sparse pages. 40 pages -> 2 calls of
20, 44 -> 2 x 22, 83 -> 3 x 27/28, 130 -> 5 x 26, 600 -> 21 calls.

pages_from_size: the page guess for a PDF whose page count is unknown (no second reader), for the
cost estimate only: one page per BYTES_PER_PAGE_GUESS bytes, at least 1 - deliberately many pages
(text PDFs have 5-50 kB a page, scans 100-400 kB), so the estimate errs on the expensive side."""
from __future__ import annotations

import math

from .errors import DocumentTooLongError
from .output_limit import OutputLimit
from .page_range import PageRange


class PageRanges:
    MARGIN = 0.8
    BYTES_PER_PAGE_GUESS = 50_000

    @classmethod
    def capacity(cls, max_tokens: int) -> int:
        """estimated output tokens of the pages one part may hold"""
        return int(max_tokens * cls.MARGIN) - OutputLimit.RESERVE

    @classmethod
    def plan(cls, name: str, pages: int, local_text: str | None, max_tokens: int) -> tuple[PageRange, ...]:
        """the ranges of the calls, in page order; one range 1..pages when one call is enough. Raises
        DocumentTooLongError when a single page alone would not fit into a part."""
        if pages < 1:
            raise ValueError(f"{name}: {pages} pages")
        if OutputLimit.estimate(pages, local_text) <= max_tokens:
            return (PageRange(1, pages),)
        needs = OutputLimit.page_needs(pages, local_text)
        capacity = cls.capacity(max_tokens)
        densest = max(needs)
        if densest > capacity:
            page = needs.index(densest) + 1
            raise DocumentTooLongError(
                f"{name}: {OutputLimit.LABEL} - Seite {page} allein braucht geschätzt {densest} Ausgabe-Tokens, "
                f"ein Teilaufruf hat höchstens {capacity}; nichts gesendet ([dokumente] max_output_tokens "
                "erhöhen, höchstens 128000, oder mit --lokal ablegen)")
        calls = len(cls._pack(needs, capacity))
        low, high = max(densest, math.ceil(sum(needs) / calls)), capacity
        while low < high:                       # the smallest part limit that still needs only `calls` parts
            middle = (low + high) // 2
            if len(cls._pack(needs, middle)) <= calls:
                high = middle
            else:
                low = middle + 1
        return tuple(cls._pack(needs, low))

    @staticmethod
    def _pack(needs: list[int], limit: int) -> list[PageRange]:
        ranges, first, load = [], 1, 0
        for number, need in enumerate(needs, start=1):
            if load and load + need > limit:
                ranges.append(PageRange(first, number - 1))
                first, load = number, 0
            load += need
        ranges.append(PageRange(first, len(needs)))
        return ranges

    @classmethod
    def pages_from_size(cls, size_bytes: int) -> int:
        return max(1, math.ceil(size_bytes / cls.BYTES_PER_PAGE_GUESS))
