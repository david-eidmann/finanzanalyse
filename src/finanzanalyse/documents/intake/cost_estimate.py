"""What an API transcription will probably cost, before it is made.

Per page: ModelCatalog.cost(model, 3850, 1420) - the tokens per page measured on a 61-page probe with
Sonnet 5.5 (docs/archiv.md), about 0.02 USD. A file counts max(1, pages) pages; a .txt has no pages:
one page per TXT_CHARS_PER_PAGE characters of its text. Once calls of this run are measured
(observe), the rate per page is the larger of the default and the observed mean - the estimate
never gets cheaper than the probe, only dearer when the run's documents are."""
from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal

from ...core.money import Money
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

    def of(self, pages: int) -> Decimal:
        return self.per_page * max(1, pages)

    @staticmethod
    def text(usd: Decimal | None) -> str:
        """'1,23 USD' (German, cents rounded half up); None: 'ohne Preis'"""
        if usd is None:
            return "ohne Preis"
        return Money.format(int((usd * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP)), "USD")

    def observe(self, cost: Decimal | None, pages: int) -> None:
        """a call of this run was measured (also a failed one with tokens)"""
        if cost is None:
            return
        self._measured_cost += cost
        self._measured_pages += max(1, pages)
