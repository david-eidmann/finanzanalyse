"""The list price of one model in USD per million tokens (claude-api skill, cached 2026-11-03;
Anthropic first-party API). cost() is an estimate: uncached input at the input price, cache writes at
1.25 times the input price (5-minute TTL) or 2 times (1-hour TTL - the parts of a document in page
ranges, cache_write_long_tokens), cache reads at the model's cache-read price, output at the output
price. batch: a call through the Message Batches API - every token at BATCH_FACTOR of its price (claude-api
skill: 50 % on input, output, cache writes and reads).

ranged_input_factor(calls): what the input of a document transcribed in `calls` parts costs, in
multiples of one uncached copy of it - every part sends the whole PDF; the first writes it into the
1-hour cache (2x), every further part reads it (cache-read price). One call: 1 (today's request,
whose small cached system prompt is left out of the estimate)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class ModelPricing:
    CACHE_WRITE_FACTOR = Decimal("1.25")      # 5-minute cache write
    CACHE_WRITE_LONG_FACTOR = Decimal("2")    # 1-hour cache write
    BATCH_FACTOR = Decimal("0.5")             # Message Batches API

    model: str
    input_usd_per_mtok: Decimal
    output_usd_per_mtok: Decimal
    cache_read_usd_per_mtok: Decimal
    currency: str = "USD"

    def cost(self, input_tokens: int, output_tokens: int, cache_write_tokens: int = 0,
             cache_read_tokens: int = 0, cache_write_long_tokens: int = 0, batch: bool = False) -> Decimal:
        """input_tokens: all input of the call, the cache writes and reads included;
        cache_write_long_tokens: the part of cache_write_tokens written with the 1-hour TTL; batch: the
        batch price"""
        uncached = max(0, input_tokens - cache_write_tokens - cache_read_tokens)
        long_writes = min(cache_write_long_tokens, cache_write_tokens)
        factor = self.BATCH_FACTOR if batch else Decimal(1)
        return factor * (Decimal(uncached) * self.input_usd_per_mtok
                + Decimal(cache_write_tokens - long_writes) * self.input_usd_per_mtok * self.CACHE_WRITE_FACTOR
                + Decimal(long_writes) * self.input_usd_per_mtok * self.CACHE_WRITE_LONG_FACTOR
                + Decimal(cache_read_tokens) * self.cache_read_usd_per_mtok
                + Decimal(output_tokens) * self.output_usd_per_mtok) / MILLION

    def ranged_input_factor(self, calls: int) -> Decimal:
        one = int(MILLION)
        if calls <= 1:
            return Decimal(1)
        ranged = self.cost(one * calls, 0, cache_write_tokens=one, cache_read_tokens=one * (calls - 1),
                           cache_write_long_tokens=one)
        return ranged / self.cost(one, 0)
