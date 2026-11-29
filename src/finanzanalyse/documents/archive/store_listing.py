"""What lies in daten/dokumente/: sidecar/original pairs and the files that do not fit (problems).
Only names and sizes - nothing is parsed here."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .archive_problem import ArchiveProblem
from .stored_name import StoredName


@dataclass
class StoreListing:
    pairs: list[tuple[StoredName, Path, Path]] = field(default_factory=list)   # name, sidecar, original
    problems: list[ArchiveProblem] = field(default_factory=list)
    temp_files: list[Path] = field(default_factory=list)   # temp_* left over by a killed write (ignored)
