"""A sidecar and the original that belongs to it, as listed in the store (nothing parsed yet)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .stored_name import StoredName


@dataclass(frozen=True)
class StoreSlot:
    name: StoredName           # of the original
    sidecar_path: Path
    original_path: Path
    index_path: str            # of the original, relative to the data dir
    sidecar_sha256: str
    size_bytes: int            # of the original
