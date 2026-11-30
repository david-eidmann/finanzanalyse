"""The models the transcription may use and their prices.

SELECTABLE: what Gunnar can choose ([dokumente] modell, --modell): Sonnet 5.5 (default) and
Opus 5.5 (handwriting, bad scans). The others are only priced because the API's refusal fallback
may answer with them (TranscriptionResult.modell then names the model that answered)."""
from __future__ import annotations

from decimal import Decimal

from .errors import TranscriptionSettingsError
from .model_pricing import ModelPricing


class ModelCatalog:
    DEFAULT = "claude-sonnet-5-5"
    SELECTABLE = ("claude-sonnet-5-5", "claude-opus-5-5")
    PRICES = {p.model: p for p in (
        # model, input, output, cache read (USD per million tokens)
        ModelPricing("claude-sonnet-5-5", Decimal("2.00"), Decimal("10.00"), Decimal("0.10")),
        ModelPricing("claude-opus-5-5", Decimal("4.00"), Decimal("20.00"), Decimal("0.20")),
        # possible refusal-fallback targets (cache read: a tenth of the input price)
        ModelPricing("claude-sonnet-5", Decimal("2.00"), Decimal("10.00"), Decimal("0.20")),
        ModelPricing("claude-opus-5", Decimal("5.00"), Decimal("25.00"), Decimal("0.50")),
        ModelPricing("claude-opus-4-8", Decimal("5.00"), Decimal("25.00"), Decimal("0.50")),
    )}

    @classmethod
    def check_selectable(cls, model: str) -> str:
        if model not in cls.SELECTABLE:
            raise TranscriptionSettingsError(
                f"Modell {model!r} ist für die Transkription nicht vorgesehen - möglich: "
                f"{', '.join(cls.SELECTABLE)}")
        return model

    @classmethod
    def pricing(cls, model: str) -> ModelPricing | None:
        """None for a model without a known price (a fallback the table does not list yet)"""
        return cls.PRICES.get(model)

    @classmethod
    def cost(cls, model: str, input_tokens: int, output_tokens: int, cache_write_tokens: int = 0,
             cache_read_tokens: int = 0, cache_write_long_tokens: int = 0) -> Decimal | None:
        """estimated cost in USD (ModelPricing.cost); None if the model's price is unknown"""
        pricing = cls.pricing(model)
        return None if pricing is None else pricing.cost(input_tokens, output_tokens, cache_write_tokens,
                                                         cache_read_tokens, cache_write_long_tokens)

    @classmethod
    def ranged_input_factor(cls, model: str, calls: int) -> Decimal | None:
        """input cost of a document in `calls` parts in multiples of one uncached copy; None: no price"""
        pricing = cls.pricing(model)
        return None if pricing is None else pricing.ranged_input_factor(calls)

    @classmethod
    def ranged_cost(cls, model: str, input_tokens: int, output_tokens: int, calls: int) -> Decimal | None:
        """estimated USD of a document sent in `calls` parts (PageRanges): input_tokens = ONE copy of
        its input, output_tokens = its whole transcript; the first part writes the input into the
        1-hour cache, the others read it (ModelPricing.ranged_input_factor). calls 1 = cost()."""
        if calls <= 1:
            return cls.cost(model, input_tokens, output_tokens)
        return cls.cost(model, input_tokens * calls, output_tokens, cache_write_tokens=input_tokens,
                        cache_read_tokens=input_tokens * (calls - 1), cache_write_long_tokens=input_tokens)
