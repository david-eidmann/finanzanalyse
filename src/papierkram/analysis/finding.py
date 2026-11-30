"""One finding of the analysis: what the data shows, the evidence, what it costs per year, how
sure the detector is, and one suggested action or question (docs/analysis.md, "Auffälligkeiten")."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    key: str                            # stable: '<kind>:<subject>', subject = series key, counterparty key, Akte ...
    kind: str                           # one of KIND_LABELS
    title: str                          # German, one line: what
    detail: str                         # German: the evidence in words (amounts, dates, counts)
    annual_effect_cents: int            # euro effect per year, >= 0 (a one-off counts once)
    confidence: float                   # 0..1
    action: str                         # ONE suggested action or short question to Gunnar
    booking_ids: tuple[int, ...] = ()   # the evidence, newest first
    counterparty: str | None = None     # display name
    akte_key: str | None = None
    alt_keys: tuple[str, ...] = ()      # the same finding under the other keys of its counterparty (aliases)
    decision: str | None = None         # gewollt | erledigt | falsch, set from finding_decision

    KIND_LABELS = {
        "abo": "Abo / Mitgliedschaft",
        "versicherung_doppelt": "Versicherung: mögliche Überschneidung",
        "preiserhoehung": "Preiserhöhung",
        "kuendigungsfrist": "Kündigungsfrist",
        "bankgebuehr": "Bank- und Kartenentgelte",
        "sollzins": "Überziehungszinsen",
        "darlehen": "Darlehen",
        "inkasso": "Inkasso / Mahngebühr",
        "bargeld": "Bargeld",
        "einmalzahlung": "Große Einzelzahlung",
        "trend": "Steigende Ausgaben",
        "doppelzahlung": "Doppelte Zahlung",
        "ausgeblieben": "Zahlung ausgeblieben",
        "neu": "Neue wiederkehrende Zahlung",
        "beendet": "Beendete Zahlung",
        "geschaeftlich": "Geschäftlich auf dem Privatkonto?",
        "unklar": "Unklare Buchungen",
    }

    @property
    def kind_label(self) -> str:
        return self.KIND_LABELS[self.kind]

    @property
    def score(self) -> float:
        """the rank: annual effect x confidence"""
        return self.annual_effect_cents * self.confidence

    @property
    def keys(self) -> tuple[str, ...]:
        return (self.key, *self.alt_keys)
