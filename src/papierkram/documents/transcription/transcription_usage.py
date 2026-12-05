"""The tokens one API call used, and what they cost - also when the answer is not used (refusal,
truncated, incomplete or unusable answer): those calls are billed as well and count in the per-file
and the run cost (TranscriptionError.usage).

parts: a usage made of several priced pieces - the attempts of one call that the server-side refusal
fallback answered on another model (usage.iterations: "the per-attempt source of truth; top-level
usage covers only the attempt that produced the returned message", claude-api skill), or the calls
of a document in page ranges (total). The token fields are then the sums, model names the models
('a+b' when they differ) and cost() prices every part at its own model. cache_write_long_tokens: the
part of cache_write_tokens written with the 1-hour TTL (priced 2x, not 1.25x).

calls: the paid API calls the usage stands for - 1 for one call (also when the fallback answered it in
a second attempt), the sum over the calls of a document in page ranges (total). The intake records it
for a paid failure (document_paid_failure.calls).

batch: the call went through the Message Batches API (usage.service_tier == 'batch') and is priced at the batch
price; a sum keeps every part's mark and is batch only when all parts are."""
from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal

from .model_catalog import ModelCatalog


@dataclass(frozen=True)
class TranscriptionUsage:
    model: str
    input_tokens: int = 0            # all input, the cache writes and reads included
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_long_tokens: int = 0
    parts: tuple["TranscriptionUsage", ...] = ()
    calls: int = 1
    batch: bool = False

    BATCH_TIER = "batch"
    ATTEMPTS = ("message", "fallback_message")      # iteration types that are model attempts

    @classmethod
    def of_message(cls, message, model: str) -> "TranscriptionUsage":
        """from an SDK message; model: the one that answered"""
        usage = message.usage
        batch = getattr(usage, "service_tier", None) == cls.BATCH_TIER
        attempts = [i for i in (getattr(usage, "iterations", None) or ()) if getattr(i, "type", None) in cls.ATTEMPTS]
        if len(attempts) > 1:
            # several attempts of ONE call: priced per model, still one paid call
            return replace(cls.total([cls._of(i, getattr(i, "model", None) or model, batch) for i in attempts]),
                           calls=1)
        return cls._of(usage, model, batch)

    @classmethod
    def _of(cls, usage, model: str, batch: bool = False) -> "TranscriptionUsage":
        write = getattr(usage, "cache_creation_input_tokens", None) or 0
        read = getattr(usage, "cache_read_input_tokens", None) or 0
        creation = getattr(usage, "cache_creation", None)
        long_writes = (getattr(creation, "ephemeral_1h_input_tokens", None) or 0) if creation is not None else 0
        return cls(model=model, input_tokens=(usage.input_tokens or 0) + write + read,
                   output_tokens=usage.output_tokens or 0, cache_write_tokens=write, cache_read_tokens=read,
                   cache_write_long_tokens=long_writes, batch=batch)

    @classmethod
    def total(cls, usages) -> "TranscriptionUsage":
        """the sum of several usages (calls of one document), each part priced at its own model;
        calls summed"""
        usages = list(usages)
        if not usages:
            raise ValueError("no usage to add up")
        if len(usages) == 1:
            return usages[0]
        parts = tuple(p for u in usages for p in (u.parts or (u,)))
        models = list(dict.fromkeys(p.model for p in parts))
        return cls(model="+".join(models), input_tokens=sum(p.input_tokens for p in parts),
                   output_tokens=sum(p.output_tokens for p in parts),
                   cache_write_tokens=sum(p.cache_write_tokens for p in parts),
                   cache_read_tokens=sum(p.cache_read_tokens for p in parts),
                   cache_write_long_tokens=sum(p.cache_write_long_tokens for p in parts), parts=parts,
                   calls=sum(u.calls for u in usages), batch=all(p.batch for p in parts))

    def cost_text(self) -> str:
        """'N Eingabe- und M Ausgabe-Tokens, geschätzt X USD (model)' - the cost of one call in German"""
        cost = self.cost()
        priced = f", geschätzt {cost.quantize(Decimal('0.01'))} USD" if cost is not None else ""
        return (f"{self.input_tokens} Eingabe- und {self.output_tokens} Ausgabe-Tokens{priced} "
                f"({self.model or 'lokal'})")

    def cost(self) -> Decimal | None:
        """estimated USD; None when a model has no known price"""
        if self.parts:
            costs = [p.cost() for p in self.parts]
            return None if any(c is None for c in costs) else sum(costs, Decimal(0))
        return ModelCatalog.cost(self.model, self.input_tokens, self.output_tokens, self.cache_write_tokens,
                                 self.cache_read_tokens, self.cache_write_long_tokens, batch=self.batch)
