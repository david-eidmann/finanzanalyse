"""What an API transcription will probably cost, before it is made.

Per page: ModelCatalog.cost(model, 3850, 1420) - the tokens per page measured on a 61-page probe with
Sonnet 5.5 (docs/archiv.md), about 0.02 USD. A file counts max(1, pages) pages; a .txt has no pages:
one page per TXT_CHARS_PER_PAGE characters of its text. Once calls of this run are measured
(observe), the rate per page is the larger of the default and the observed mean - the estimate
never gets cheaper than the probe, only dearer when the run's documents are.

A document in page ranges (calls > 1, PageRanges): every call sends the whole PDF - the first writes
it into the 1-hour cache, the others read it - and the output is the whole transcript once:
ModelCatalog.ranged_cost(model, pages x 3850, pages x 1420, calls), scaled by the same observed rate.
Its measured cost is observed per page of a single call (divided by that ranged factor), so a
ranged document does not make the next short one look dearer. rest(): the estimate of the parts of
a document still to call (they read the cache) - the question RunBudget.gate asks between calls.

A document of a locally read type (EXTRACTED) costs one header-only call: header(chars), from the
sizes next to the header prompt (HeaderPrompt) - no pages, no transcript output.

Not thread-safe by itself: RunBudget calls it under its lock."""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

from ...core.money import Money
from ..transcription.header_prompt import HeaderPrompt
from ..transcription.model_catalog import ModelCatalog
from .intake_error import IntakeError


class CostEstimate:
    INPUT_TOKENS_PER_PAGE = 3850
    OUTPUT_TOKENS_PER_PAGE = 1420
    TXT_CHARS_PER_PAGE = 3000

    def __init__(self, model: str):
        default = ModelCatalog.cost(model, self.INPUT_TOKENS_PER_PAGE, self.OUTPUT_TOKENS_PER_PAGE)
        if default is None:
            raise IntakeError(f"Modell {model!r} hat keinen bekannten Preis - keine Kostenschätzung möglich")
        self.model = model
        self.default_per_page = default
        self._measured_cost = Decimal(0)
        self._measured_pages = 0

    @classmethod
    def pages(cls, pages: int | None, local_text: str | None = None, is_text: bool = False) -> int:
        """the pages a file is charged for"""
        if is_text:
            return max(1, math.ceil(len(local_text or "") / cls.TXT_CHARS_PER_PAGE))
        return max(1, pages or 0)

    @property
    def per_page(self) -> Decimal:
        if not self._measured_pages:
            return self.default_per_page
        return max(self.default_per_page, self._measured_cost / self._measured_pages)

    def of(self, pages: int, calls: int = 1) -> Decimal:
        """the estimate of a document of `pages` pages sent in `calls` calls (1: one ordinary call)"""
        return self.per_page * max(1, pages) * self._ranged_factor(pages, calls)

    def header(self, chars: int) -> Decimal:
        """the estimate of a header-only call on a locally extracted text of `chars` characters
        (HeaderPrompt: fixed overhead + the part of the text the call sees, a fixed output) - not
        scaled by the observed rate per page, and such a call is not observed per page"""
        return ModelCatalog.cost(self.model, HeaderPrompt.input_tokens(chars), HeaderPrompt.OUTPUT_TOKENS)

    def document(self, pages: int, calls: int = 1, header_chars: int | None = None) -> Decimal:
        """the estimate of one planned document: a header-only call when header_chars is given (the
        length of its extracted text), else of(pages, calls) - the one rule preview, run and budget use"""
        if header_chars is not None:
            return self.header(header_chars)
        return self.of(pages, calls)

    def rest(self, document_pages: int, rest_pages: int, rest_calls: int) -> Decimal:
        """the estimate of the last rest_calls calls of a document in page ranges, writing rest_pages
        pages: each reads the whole document (document_pages) from the cache"""
        if rest_calls < 1:
            return Decimal(0)
        one_copy = self.INPUT_TOKENS_PER_PAGE * max(1, document_pages)
        cost = ModelCatalog.cost(self.model, one_copy * rest_calls, self.OUTPUT_TOKENS_PER_PAGE * max(1, rest_pages),
                                 cache_read_tokens=one_copy * rest_calls)
        return cost * self.per_page / self.default_per_page

    def _ranged_factor(self, pages: int, calls: int) -> Decimal:
        """what `calls` calls of a document cost against one call of it (1 for one call)"""
        if calls <= 1:
            return Decimal(1)
        pages = max(1, pages)
        tokens = (self.INPUT_TOKENS_PER_PAGE * pages, self.OUTPUT_TOKENS_PER_PAGE * pages)
        return ModelCatalog.ranged_cost(self.model, *tokens, calls) / ModelCatalog.cost(self.model, *tokens)

    @staticmethod
    def text(usd: Decimal | None) -> str:
        """'1,23 USD' (German, cents rounded half up); None: 'ohne Preis'"""
        if usd is None:
            return "ohne Preis"
        return Money.format(int((usd * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP)), "USD")

    def observe(self, cost: Decimal | None, pages: int, calls: int = 1) -> None:
        """a document of this run was measured (also a failed one with tokens); calls: the calls it was
        planned in - its cost counts as that of one call (see above)"""
        if cost is None:
            return
        self._measured_cost += cost / self._ranged_factor(pages, calls)
        self._measured_pages += max(1, pages)
