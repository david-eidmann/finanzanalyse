"""The [transkription] table of a sidecar: who transcribed it, when, at what cost, and the
fingerprints of the model-owned fields as the transcription wrote them ([transkription.stand])."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field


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

    def to_dict(self) -> dict:
        return {"quelle": self.quelle, "modell": self.modell, "prompt_version": self.prompt_version,
                "datum": self.datum.isoformat(), "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens, "stand": dict(self.stand)}
