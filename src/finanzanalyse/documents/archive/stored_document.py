"""One document in the store: the original, its sidecar (read) and where both lie."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .document_header import DocumentHeader
from .sidecar import Sidecar


@dataclass(frozen=True)
class StoredDocument:
    sidecar: Sidecar
    sidecar_path: Path
    original_path: Path
    index_path: str            # 'dokumente/<jahr>/<datei>', relative to the data dir
    sidecar_sha256: str        # of the sidecar file as read (a rewrite checks it is unchanged)

    @property
    def header(self) -> DocumentHeader:
        return self.sidecar.header

    @property
    def text(self) -> str:
        return self.sidecar.text

    @property
    def sha256(self) -> str:
        return self.sidecar.header.id

    @property
    def file_name(self) -> str:
        return self.original_path.name
