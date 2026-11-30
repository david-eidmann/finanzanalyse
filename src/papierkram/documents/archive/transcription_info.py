"""The [transkription] table of a sidecar: who transcribed it, when, at what cost, and the
fingerprints of the model-owned fields as the transcription wrote them ([transkription.stand]).

kosten_usd: the measured cost of the API call(s) of this transcription (TranscriptionUsage.cost: every
call and fallback part at its own model, cache writes and reads at their prices) - None for local
transcriptions, for a model without a price and for every sidecar written before the field existed
(then ArchiveCost estimates from the tokens). input_tokens/output_tokens stay the sums over all calls."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class TranscriptionInfo:
    SOURCES = ("api", "lokal")

    quelle: str
    modell: str
    prompt_version: int
    datum: dt.date
    input_tokens: int = 0
    output_tokens: int = 0
    stand: dict[str, str] = field(default_factory=dict)
    kosten_usd: Decimal | None = None

    def to_dict(self) -> dict:
        return {"quelle": self.quelle, "modell": self.modell, "prompt_version": self.prompt_version,
                "datum": self.datum.isoformat(), "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens, "stand": dict(self.stand),
                "kosten_usd": str(self.kosten_usd) if self.kosten_usd is not None else None}
