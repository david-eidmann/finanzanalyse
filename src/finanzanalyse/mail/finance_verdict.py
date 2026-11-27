"""Result of the finance pre-filter for one message."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FinanceVerdict:
    category: str | None   # winning class ('versicherung', 'bank', ...) or None when not relevant
    level: str | None      # 'hoch', 'mittel' or None
    score: int
    reason: str            # e.g. 'Absender generali.de; Betreff: Beitragsanpassung'
    signals: str           # e.g. 'preis,frist' ('' = none)

    @classmethod
    def irrelevant(cls, reason: str = "", signals: str = "") -> "FinanceVerdict":
        return cls(None, None, 0, reason, signals)
