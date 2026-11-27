"""One file in the bank manifest (see BankManifest)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ManifestEntry:
    sha256: str
    size: int
    added: str                    # ISO date the file was first backed up
    missing_since: str | None = None
