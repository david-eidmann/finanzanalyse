"""What one call of the compose window script reported: done or not, how many matching compose windows there
were (after 'close': how many are left) and a short reason when not done."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WindowAction:
    done: bool
    windows: int
    reason: str = ""
