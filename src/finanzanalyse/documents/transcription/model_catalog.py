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
        ModelPricing("claude-sonnet-5-5", Decimal("2.00"), Decimal("10.00")),
        ModelPricing("claude-opus-5-5", Decimal("4.00"), Decimal("20.00")),
        # possible refusal-fallback targets
        ModelPricing("claude-sonnet-5", Decimal("2.00"), Decimal("10.00")),
        ModelPricing("claude-opus-5", Decimal("5.00"), Decimal("25.00")),
        ModelPricing("claude-opus-4-8", Decimal("5.00"), Decimal("25.00")),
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
    def cost(cls, model: str, input_tokens: int, output_tokens: int) -> Decimal | None:
        """estimated cost in USD; None if the model's price is unknown"""
        pricing = cls.pricing(model)
        return None if pricing is None else pricing.cost(input_tokens, output_tokens)
