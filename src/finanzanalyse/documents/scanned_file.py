"""A file found below dokumente/ of an Akte or in _unsortiert/; name is None when the file name
violates the scheme (then it is reported, not indexed)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .document_name import DocumentName


@dataclass(frozen=True)
class ScannedFile:
    file: Path
    index_path: str             # 'akten/<bereich>/<akte>/dokumente/<name>'
    sha256: str
    size: int
    akte_key: str | None        # None in _unsortiert/
    name: DocumentName | None
