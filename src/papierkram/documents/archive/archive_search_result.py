"""The result of a search: the step that found something (or the last one tried) and its hits."""
from __future__ import annotations

from dataclasses import dataclass, field

from .archive_search_hit import ArchiveSearchHit


@dataclass
class ArchiveSearchResult:
    STEP_LABELS = {
        1: "Schlagwörter und alle Suchwörter",
        2: "einzelne Suchwörter oder Wortanfänge",
        3: "auf verwandte Schlagwörter ausgeweitet",
        4: "Schlagwörter als Volltext",
    }

    step: int | None                       # None: nothing found in any step
    hits: list[ArchiveSearchHit] = field(default_factory=list)
    tried: list[int] = field(default_factory=list)
    filter_notes: list[str] = field(default_factory=list)   # 'arbeit (mit gärtnerei, coramaps)'

    @property
    def step_label(self) -> str:
        return self.STEP_LABELS.get(self.step, "nichts gefunden")

    def to_dict(self) -> dict:
        return {"stufe": self.step, "stufe_text": self.step_label, "versucht": self.tried,
                "filter": self.filter_notes, "treffer": [h.to_dict() for h in self.hits]}
