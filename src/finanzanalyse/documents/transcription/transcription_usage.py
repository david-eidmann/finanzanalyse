"""The tokens one API call used, and what they cost - also when the answer is not used (refusal,
truncated, incomplete or unusable answer): those calls are billed as well and count in the per-file
and the run cost (TranscriptionError.usage)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from .model_catalog import ModelCatalog


@dataclass(frozen=True)
class TranscriptionUsage:
    model: str
    input_tokens: int = 0            # all input, the cache writes and reads included
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0

    @classmethod
    def of_message(cls, message, model: str) -> "TranscriptionUsage":
        """from an SDK message; model: the one that answered"""
        usage = message.usage
        write = getattr(usage, "cache_creation_input_tokens", None) or 0
        read = getattr(usage, "cache_read_input_tokens", None) or 0
        return cls(model=model, input_tokens=(usage.input_tokens or 0) + write + read,
                   output_tokens=usage.output_tokens or 0, cache_write_tokens=write, cache_read_tokens=read)

    def cost_text(self) -> str:
        """'N Eingabe- und M Ausgabe-Tokens, geschätzt X USD (model)' - the cost of one call in German"""
        cost = self.cost()
        priced = f", geschätzt {cost.quantize(Decimal('0.01'))} USD" if cost is not None else ""
        return (f"{self.input_tokens} Eingabe- und {self.output_tokens} Ausgabe-Tokens{priced} "
                f"({self.model or 'lokal'})")

    def cost(self) -> Decimal | None:
        """estimated USD; None when the model has no known price"""
        return ModelCatalog.cost(self.model, self.input_tokens, self.output_tokens, self.cache_write_tokens,
                                 self.cache_read_tokens)
