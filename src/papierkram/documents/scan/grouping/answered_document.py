"""One document as a grouping answer gives it: page refs in reading order and what the model saw."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AnsweredDocument:
    refs: tuple[str, ...]
    title: str = ""
    sender: str = ""
    date: str = ""
    expected: int | None = None
    missing: tuple[str, ...] = ()
    confidence: str = "mittel"
    reason: str = ""
