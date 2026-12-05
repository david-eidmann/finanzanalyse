"""The models the transcription may use and their prices.

SELECTABLE: what Gunnar can choose ([dokumente] modell, --modell): Sonnet 5.5 (default) and
Opus 5.5 (handwriting, bad scans). The others are only priced because the API's refusal fallback
may answer with them (TranscriptionResult.modell then names the model that answered), or because
the scan stages may use them (Haiku 5.5 for the cheap page check; check_priced is their gate -
SELECTABLE stays the transcription's choice). claude-fable-5-2 is only priced (a possible fallback), no
default selects it."""
from __future__ import annotations

from decimal import Decimal

from .errors import TranscriptionSettingsError
from .model_pricing import ModelPricing


class ModelCatalog:
    DEFAULT = "claude-sonnet-5-5"
    SELECTABLE = ("claude-sonnet-5-5", "claude-opus-5-5")
    NO_REFUSAL_FALLBACK = ("claude-haiku-5-5",)
    PRICES = {p.model: p for p in (
        # model, input, output, cache read (USD per million tokens)
        ModelPricing("claude-sonnet-5-5", Decimal("2.00"), Decimal("10.00"), Decimal("0.10")),
        ModelPricing("claude-opus-5-5", Decimal("4.00"), Decimal("20.00"), Decimal("0.20")),
        # scan stages (documents/scan/ai): the cheap check; the second one is only priced, nothing selects it
        ModelPricing("claude-haiku-5-5", Decimal("0.10"), Decimal("0.50"), Decimal("0.01")),
        ModelPricing("claude-fable-5-2", Decimal("8.00"), Decimal("40.00"), Decimal("0.20")),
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
    def check_priced(cls, model: str, what: str) -> str:
        """a model a paid stage may use only with a known price (the budget needs it); what: e.g. '[scan] lese_modell'"""
        if model not in cls.PRICES:
            raise TranscriptionSettingsError(
                f"{what} = {model!r}: Modell ohne bekannten Preis - möglich: {', '.join(sorted(cls.PRICES))}")
        return model

    @classmethod
    def has_refusal_fallback(cls, model: str) -> bool:
        """the server-side refusal fallback exists for the model (claude-api skill: not for Haiku 5.5)"""
        return model not in cls.NO_REFUSAL_FALLBACK

    @classmethod
    def pricing(cls, model: str) -> ModelPricing | None:
        """None for a model without a known price (a fallback the table does not list yet)"""
        return cls.PRICES.get(model)

    @classmethod
    def cost(cls, model: str, input_tokens: int, output_tokens: int, cache_write_tokens: int = 0,
             cache_read_tokens: int = 0, cache_write_long_tokens: int = 0, batch: bool = False) -> Decimal | None:
        """estimated cost in USD (ModelPricing.cost; batch: the batch price); None if the model's price is
        unknown"""
        pricing = cls.pricing(model)
        return None if pricing is None else pricing.cost(input_tokens, output_tokens, cache_write_tokens,
                                                         cache_read_tokens, cache_write_long_tokens, batch=batch)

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
