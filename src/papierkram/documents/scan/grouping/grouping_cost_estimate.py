"""The estimated cost of one grouping call, before it is sent (for the run budget): input tokens from the
characters of system text and window text (measured on real windows: ~1.8 characters per token for German
transcripts with Markdown; 1.7 is used to stay on the safe side) plus a fixed amount per page image, output
tokens as measured (up to ~8k on a 40-page window; 10k assumed, 12k for a clarification at xhigh)."""
from __future__ import annotations

from decimal import Decimal

from ...transcription.model_catalog import ModelCatalog


class GroupingCostEstimate:
    CHARS_PER_TOKEN = 1.7
    TOKENS_PER_IMAGE = 2000
    OUTPUT_TOKENS = 10_000
    CLARIFY_OUTPUT_TOKENS = 12_000

    def usd(self, model: str, characters: int, images: int) -> Decimal:
        tokens_in = int(characters / self.CHARS_PER_TOKEN) + images * self.TOKENS_PER_IMAGE
        tokens_out = self.CLARIFY_OUTPUT_TOKENS if images else self.OUTPUT_TOKENS
        cost = ModelCatalog.cost(model, tokens_in, tokens_out)
        return cost if cost is not None else Decimal(0)
