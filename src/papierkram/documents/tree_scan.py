"""Result of AkteTreeScanner: the Akten (key -> akte.toml path or None), the files of the former
document folders (legacy, not indexed) and the problems."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .scanned_file import ScannedFile
from .sync_problem import SyncProblem


@dataclass
class TreeScan:
    akten: dict[str, Path | None] = field(default_factory=dict)   # akte_key -> akte.toml or None
    files: list[ScannedFile] = field(default_factory=list)        # legacy dokumente/ and _unsortiert/
    problems: list[SyncProblem] = field(default_factory=list)
