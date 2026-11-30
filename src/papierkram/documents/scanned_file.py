"""A file in a former document folder of akten/ (dokumente/ of an Akte or _unsortiert/): legacy until
the owner removes it from git. It is hashed so the sync can tell whether the archive already holds
it; it is never indexed."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ScannedFile:
    file: Path
    index_path: str             # 'akten/<bereich>/<akte>/dokumente/<name>'
    sha256: str
    size: int
    akte_key: str | None        # None in _unsortiert/
    folder: str                 # the legacy folder it lies in: 'akten/<bereich>/<akte>/dokumente'
