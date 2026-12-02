"""A paid call for a page whose answer could not be used (refusal, truncated, not matching the schema).

It is remembered in the page record (PageRecord.failures, stored as 'fehlversuche') so a run does not pay for
the same page again and again: ReadingRun skips a stage of a page that already has MAX_PER_STAGE failures for
the current prompt version (a new prompt version tries again). stage: 'pruefen' | 'lesen' | 'klaeren' |
'drittlesen' (the tie-break, TieBreakPrompt.VERSION); grund: the German reason (scrubbed); usage/usd: what it cost."""
from __future__ import annotations

from dataclasses import dataclass

from .record_fields import RecordFields


@dataclass(frozen=True)
class PageFailure:
    stage: str
    model: str
    prompt_version: int
    grund: str
    usage: dict
    usd: str
    datum: str

    FIELDS = ("stage", "model", "prompt_version", "grund", "usage", "usd", "datum")
    STAGES = ("pruefen", "lesen", "klaeren", "drittlesen")
    MAX_PER_STAGE = 2

    def __post_init__(self):
        if self.stage not in self.STAGES:
            raise ValueError(f"PageFailure: Stufe {self.stage!r} unbekannt")

    def to_dict(self) -> dict:
        return {"stage": self.stage, "model": self.model, "prompt_version": self.prompt_version,
                "grund": self.grund, "usage": dict(self.usage), "usd": self.usd, "datum": self.datum}

    @classmethod
    def from_dict(cls, data: dict) -> "PageFailure":
        RecordFields.check(data, cls.FIELDS, "PageFailure")
        return cls(stage=str(data["stage"]), model=str(data["model"]), prompt_version=int(data["prompt_version"]),
                   grund=str(data["grund"]), usage=dict(data["usage"]), usd=str(data["usd"]),
                   datum=str(data["datum"]))
