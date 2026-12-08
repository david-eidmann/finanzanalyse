"""One step of 'scan anmerkungen plan|anwenden': the open marks it settles (ids), the page, and what it does -
a fix command (outcome 'schritt', the command line exactly as Gunnar would type it), nothing because the plan
already says so ('nichts'), or an error of the plan editor ('geht_nicht', the mark stays open)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AnnotationStep:
    ids: tuple[str, ...]
    mark: str
    ref: str
    outcome: str                      # schritt | nichts | geht_nicht
    text: str                         # the command, or why nothing / why not
    documents: tuple[int, ...] = ()   # documents touched (for the report)

    OUTCOMES = ("schritt", "nichts", "geht_nicht")

    @property
    def settles(self) -> bool:
        """the marks count as done after 'anwenden' (a step done or nothing to do)"""
        return self.outcome != "geht_nicht"

    def record(self) -> str:
        """what the annotation keeps as its step"""
        return self.text if self.outcome == "schritt" else f"nichts zu tun: {self.text}"

    def line(self) -> str:
        head = f"{', '.join(self.ids)} {self.mark} {self.ref}: "
        if self.outcome == "schritt":
            return head + self.text
        if self.outcome == "nichts":
            return head + f"nichts zu tun ({self.text})"
        return head + f"geht nicht: {self.text}"

    def to_dict(self) -> dict:
        return {"kennungen": list(self.ids), "marke": self.mark, "seite": self.ref, "ergebnis": self.outcome,
                "text": self.text, "dokumente": list(self.documents)}
