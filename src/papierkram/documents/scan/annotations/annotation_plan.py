"""What AnnotationPlanner made of the open marks: the steps in the order they run, the conflicts (marks of one
page that contradict each other - none of them runs), the marks for the agent (nochmal_lesen, dublette, free
text) and the 'ok' marks (nothing to change; 'anwenden' ticks them off)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .annotation import Annotation
from .annotation_step import AnnotationStep


@dataclass
class AnnotationPlan:
    steps: list[AnnotationStep] = field(default_factory=list)
    conflicts: list[dict] = field(default_factory=list)         # {"kennungen", "seite", "grund"}
    for_agent: list[Annotation] = field(default_factory=list)
    checked: list[Annotation] = field(default_factory=list)

    @property
    def commands(self) -> list[AnnotationStep]:
        return [s for s in self.steps if s.outcome == "schritt"]

    def to_dict(self, describe) -> dict:
        return {"schritte": [s.to_dict() for s in self.steps], "konflikte": self.conflicts,
                "fuer_den_agenten": [dict(a.to_dict(), ort=describe(a)) for a in self.for_agent],
                "geprueft": [a.id for a in self.checked]}
