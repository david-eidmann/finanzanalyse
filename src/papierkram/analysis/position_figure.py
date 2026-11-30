"""One figure of the financial position: its value, the period it rests on and what is missing
(docs/analysis.md, "Finanzlage"). A figure that cannot be computed says why instead of a value."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PositionFigure:
    key: str                                   # income | spending | savings_rate | ...
    label: str                                 # German
    value_text: str                            # formatted value, or NOT_COMPUTABLE
    period_text: str
    coverage_text: str                         # what the figure rests on and what is missing
    parts: tuple[tuple[str, str], ...] = ()    # (label, value text)

    NOT_COMPUTABLE = "nicht berechenbar"

    @classmethod
    def not_computable(cls, key: str, label: str, period_text: str, reason: str) -> "PositionFigure":
        return cls(key, label, cls.NOT_COMPUTABLE, period_text, f"Nicht berechenbar: {reason}.")

    @property
    def computable(self) -> bool:
        return self.value_text != self.NOT_COMPUTABLE

    def to_dict(self) -> dict:
        return {"key": self.key, "label": self.label, "value_text": self.value_text,
                "period_text": self.period_text, "coverage_text": self.coverage_text,
                "parts": [{"label": label, "value_text": value} for label, value in self.parts]}
