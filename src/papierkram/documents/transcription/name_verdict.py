"""The answer of a name classification call (NameQuestion): familie | nicht_familie | unklar, the listed
first name it refers to, and the usage of the call (its cost counts into the run)."""
from __future__ import annotations

from dataclasses import dataclass

from .transcription_usage import TranscriptionUsage


@dataclass(frozen=True)
class NameVerdict:
    FAMILY, NOT_FAMILY, UNCLEAR = "familie", "nicht_familie", "unklar"
    VALUES = (FAMILY, NOT_FAMILY, UNCLEAR)

    verdict: str
    first_name: str = ""
    usage: TranscriptionUsage | None = None

    @property
    def local(self) -> bool:
        """family or unclear: the local path (only 'nicht_familie' clears the normal way)"""
        return self.verdict != self.NOT_FAMILY
