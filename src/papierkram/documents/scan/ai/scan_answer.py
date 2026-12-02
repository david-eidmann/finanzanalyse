"""The parsed answer of one scan call: the JSON object, the model that answered (a refusal fallback may differ
from the one asked), its usage and the wall-clock seconds of the call."""
from __future__ import annotations

from dataclasses import dataclass

from ...transcription.transcription_usage import TranscriptionUsage


@dataclass(frozen=True)
class ScanAnswer:
    answer: dict
    model: str
    usage: TranscriptionUsage
    seconds: float = 0.0
