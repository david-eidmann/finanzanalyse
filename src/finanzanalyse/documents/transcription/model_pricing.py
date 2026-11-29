"""The list price of one model in USD per million tokens (claude-api skill, cached 2026-11-03;
Anthropic first-party API). cost() is an estimate: uncached input at the input price, cache writes
(5-minute TTL, the only one the transcription uses) at 1.25 times the input price, cache reads at
the model's cache-read price, output at the output price."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class ModelPricing:
    CACHE_WRITE_FACTOR = Decimal("1.25")      # 5-minute cache write

    model: str
    input_usd_per_mtok: Decimal
    output_usd_per_mtok: Decimal
    cache_read_usd_per_mtok: Decimal
    currency: str = "USD"

    def cost(self, input_tokens: int, output_tokens: int, cache_write_tokens: int = 0,
             cache_read_tokens: int = 0) -> Decimal:
        """input_tokens: all input of the call, the cache writes and reads included"""
        uncached = max(0, input_tokens - cache_write_tokens - cache_read_tokens)
        return (Decimal(uncached) * self.input_usd_per_mtok
                + Decimal(cache_write_tokens) * self.input_usd_per_mtok * self.CACHE_WRITE_FACTOR
                + Decimal(cache_read_tokens) * self.cache_read_usd_per_mtok
                + Decimal(output_tokens) * self.output_usd_per_mtok) / MILLION
