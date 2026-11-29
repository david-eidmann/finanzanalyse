"""The list price of one model in USD per million tokens (claude-api skill, cached 2026-11-03;
Anthropic first-party API). cost() is an estimate: cache reads/writes are counted at the input
price."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class ModelPricing:
    model: str
    input_usd_per_mtok: Decimal
    output_usd_per_mtok: Decimal
    currency: str = "USD"

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        return (Decimal(input_tokens) * self.input_usd_per_mtok
                + Decimal(output_tokens) * self.output_usd_per_mtok) / MILLION
