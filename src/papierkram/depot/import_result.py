"""Outcome of importing one export file."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ImportResult:
    file_name: str
    depot_number: str
    exported_at: str
    positions: int
    is_new: bool              # False: the identical file was imported before, nothing changed
