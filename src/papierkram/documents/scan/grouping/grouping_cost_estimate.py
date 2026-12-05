"""The estimated cost of one grouping call, before it is sent (for the run budget): input tokens from the
characters of system text and window text (measured on real windows: ~1.8 characters per token for German
transcripts with Markdown; 1.7 is used to stay on the safe side) plus a fixed amount per page image, output
tokens as measured (up to ~8k on a 40-page window; 10k assumed, 12k for a clarification at xhigh). batch: a call
queued for the Message Batches API ('scan lauf --batch') - at the batch price (ModelCatalog, the one place
of the batch factor)."""
from __future__ import annotations

from decimal import Decimal

from ...transcription.model_catalog import ModelCatalog


class GroupingCostEstimate:
    CHARS_PER_TOKEN = 1.7
    TOKENS_PER_IMAGE = 2000
    OUTPUT_TOKENS = 10_000
    CLARIFY_OUTPUT_TOKENS = 12_000
    # for the dry run, before anything is grouped (measured on real ranges A/B: 0.011 / 0.008 USD per page incl.
    # clarification; A 61 pages -> 20 documents, B 127 -> 64, pilot 27 -> 11: ~2.5 pages per document;
    # transcripts ~3000 characters per content page)
    USD_PER_PAGE = Decimal("0.011")
    PAGES_PER_DOCUMENT = Decimal("2.5")
    CHARS_PER_PAGE = 3000

    def usd(self, model: str, characters: int, images: int, batch: bool = False) -> Decimal:
        tokens_in = int(characters / self.CHARS_PER_TOKEN) + images * self.TOKENS_PER_IMAGE
        tokens_out = self.CLARIFY_OUTPUT_TOKENS if images else self.OUTPUT_TOKENS
        cost = ModelCatalog.cost(model, tokens_in, tokens_out, batch=batch)
        return cost if cost is not None else Decimal(0)
