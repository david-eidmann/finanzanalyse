"""One row of document_paid_failure: what API calls cost for a file (sha256) that is not in the
archive, and why the last of them failed. The reason codes of the table (migration 0202) and the
mapping of a failure to its code (reason_of)."""
from __future__ import annotations

import dataclasses
import datetime as dt
from decimal import Decimal

from ..intake.cost_estimate import CostEstimate
from ..transcription.errors import (InvalidTranscriptionResponseError, TranscriptionError,
                                    TranscriptionIncompleteError, TranscriptionRefusedError,
                                    TranscriptionStoppedError, TranscriptionTruncatedError)


@dataclasses.dataclass(frozen=True)
class PaidFailure:
    TRUNCATED, REFUSED, BAD_ANSWER, INCOMPLETE, STORE, BUDGET, ABORTED, OTHER = (
        "abgeschnitten", "abgelehnt", "antwort_unlesbar", "unvollstaendig", "ablage", "budget", "abbruch",
        "sonstiges")
    LABELS = {TRUNCATED: "Antwort an der Ausgabegrenze abgeschnitten", REFUSED: "vom Modell abgelehnt",
              BAD_ANSWER: "Antwort nicht lesbar", INCOMPLETE: "Abschrift unvollständig (Seiten fehlen)",
              STORE: "Ablage nach bezahlter Abschrift gescheitert", BUDGET: "Budget zwischen zwei Aufrufen erreicht",
              ABORTED: "Lauf zwischen zwei Aufrufen abgebrochen", OTHER: "anderer Fehler nach dem Aufruf"}
    _BY_ERROR = ((TranscriptionTruncatedError, TRUNCATED), (TranscriptionRefusedError, REFUSED),
                 (InvalidTranscriptionResponseError, BAD_ANSWER), (TranscriptionIncompleteError, INCOMPLETE),
                 (TranscriptionStoppedError, BUDGET))

    sha256: str
    reason: str
    reason_text: str
    max_tokens: int                     # output limit of the last failed call
    calls: int                          # paid API calls so far, all failures summed
    cost_usd: Decimal | None            # sum; None = nothing priced
    first_failed: dt.date
    last_failed: dt.date

    @classmethod
    def reason_of(cls, error: BaseException) -> str:
        """the code for a failure after a paid call: an error class may name its own (attribute
        paid_reason, one of LABELS); a failure that is no transcription error is a store failure"""
        own = getattr(error, "paid_reason", None)
        if own in cls.LABELS:
            return own
        for error_class, code in cls._BY_ERROR:
            if isinstance(error, error_class):
                return code
        return cls.OTHER if isinstance(error, TranscriptionError) else cls.STORE

    @property
    def label(self) -> str:
        return self.LABELS.get(self.reason, self.reason)

    @property
    def retryable_by_limit(self) -> bool:
        """a cut-off answer is tried again by itself once the output limit is higher"""
        return self.reason == self.TRUNCATED

    def cost_text(self) -> str:
        calls = f"{self.calls} Aufruf" + ("e" if self.calls != 1 else "")
        return calls + (f", {CostEstimate.text(self.cost_usd)}" if self.cost_usd is not None else ", Kosten unbekannt")

    def to_dict(self) -> dict:
        return {"id": self.sha256, "grund": self.reason, "grund_text": self.label, "text": self.reason_text,
                "max_tokens": self.max_tokens, "aufrufe": self.calls,
                "kosten_usd": str(self.cost_usd) if self.cost_usd is not None else None,
                "zuerst": self.first_failed.isoformat(), "zuletzt": self.last_failed.isoformat()}
