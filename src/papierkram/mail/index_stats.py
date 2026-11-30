"""Counters of one 'papierkram mail index' run."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class IndexStats:
    files: int = 0
    files_unchanged: int = 0
    files_rewritten: int = 0
    files_removed: int = 0
    bytes_read: int = 0
    messages_read: int = 0
    messages_new: int = 0
    copies_known: int = 0          # same Message-ID already indexed (other folder or earlier run)
    parse_errors: int = 0
    flags_changed: int = 0
    orphans_removed: int = 0
    reclassified: int = 0
    seconds: float = 0.0
