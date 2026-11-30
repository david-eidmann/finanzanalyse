"""A document in page ranges stopped between two calls because the run was aborted (Ctrl+C, a refused
key, too many API errors in a row) - not because of the budget: nothing is stored, the usage holds
every call made for it, and it is remembered as a paid failure of reason 'abbruch' (PaidFailure)."""
from __future__ import annotations

from ..notfiled.paid_failure import PaidFailure
from ..transcription.errors import TranscriptionStoppedError
from ..transcription.transcription_usage import TranscriptionUsage


class RunAbortedStopError(TranscriptionStoppedError):
    paid_reason = PaidFailure.ABORTED

    @classmethod
    def of(cls, name: str, planned_calls: int, usage: TranscriptionUsage | None) -> "RunAbortedStopError":
        done = usage.calls if usage is not None else 0
        return cls(f"{name}: nach {done} von {planned_calls} Teilaufrufen angehalten, weil der Lauf abgebrochen "
                   "wurde - nichts gespeichert, die bezahlten Teile sind vermerkt; erneut senden nur mit "
                   "--nochmal").with_usage(usage)
