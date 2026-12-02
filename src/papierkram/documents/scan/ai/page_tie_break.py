"""One tie-break ('Drittlesung') of a page as cached in the page record (PageRecord key 'drittlesungen').

basis: TieBreakPrompt.basis of the two transcripts it decided (a newer reading makes it stale); edge and
rotation: how the page was sent (BAND_EDGE, upright); entscheide: one dict per disputed place - nr, lesung and
pruefung (the two values shown, '' = no number there), befund (gelesen | nicht_vorhanden | unleserlich), wert,
begruendung. What it settles: TieBreakSettlement."""
from __future__ import annotations

from dataclasses import dataclass

from .record_fields import RecordFields

DECISION_FIELDS = ("nr", "lesung", "pruefung", "befund", "wert", "begruendung")


@dataclass(frozen=True)
class PageTieBreak:
    model: str
    prompt_version: int
    basis: str
    edge: int
    rotation: int
    usage: dict
    usd: str
    datum: str
    entscheide: tuple[dict, ...] = ()

    FIELDS = ("model", "prompt_version", "basis", "edge", "rotation", "usage", "usd", "datum", "entscheide")
    art = "drittlesung"         # progress line ('[n/N] drittgelesen 1.2 drittlesung ...')

    def by_number(self) -> dict[int, dict]:
        return {int(d["nr"]): d for d in self.entscheide}

    def to_dict(self) -> dict:
        return {"model": self.model, "prompt_version": self.prompt_version, "basis": self.basis, "edge": self.edge,
                "rotation": self.rotation, "usage": dict(self.usage), "usd": self.usd, "datum": self.datum,
                "entscheide": [dict(d) for d in self.entscheide]}

    @classmethod
    def from_dict(cls, data: dict) -> "PageTieBreak":
        RecordFields.check(data, cls.FIELDS, "PageTieBreak")
        decisions = tuple(dict(RecordFields.check(d, DECISION_FIELDS, "PageTieBreak.entscheide"))
                          for d in data["entscheide"])
        return cls(model=str(data["model"]), prompt_version=int(data["prompt_version"]), basis=str(data["basis"]),
                   edge=int(data["edge"]), rotation=int(data["rotation"]), usage=dict(data["usage"]),
                   usd=str(data["usd"]), datum=str(data["datum"]), entscheide=decisions)
