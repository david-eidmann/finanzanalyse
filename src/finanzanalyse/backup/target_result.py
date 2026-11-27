"""Outcome of one backup target (local folder or cloud folder)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class TargetResult:
    target: str                 # 'lokal' or 'Cloud'
    folder: str
    error: str | None = None
    files_written: int = 0
    files_removed: int = 0
    bank_files_uploaded: int = 0
