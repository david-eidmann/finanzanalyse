"""Result of AkteTreeScanner: the Akten (key -> akte.toml path or None), the files and problems."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .scanned_file import ScannedFile
from .sync_problem import SyncProblem


@dataclass
class TreeScan:
    akten: dict[str, Path | None] = field(default_factory=dict)   # akte_key -> akte.toml or None
    files: list[ScannedFile] = field(default_factory=list)
    problems: list[SyncProblem] = field(default_factory=list)

    @property
    def documents(self) -> list[ScannedFile]:
        """the files with a valid name - these go into the index"""
        return [f for f in self.files if f.name is not None]
