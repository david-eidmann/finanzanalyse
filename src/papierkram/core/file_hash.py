"""SHA-256 of files, streamed (archive names, import_file.sha256, backup checks)."""
from __future__ import annotations

import hashlib
from pathlib import Path


class FileHash:
    CHUNK = 1 << 20

    @classmethod
    def sha256(cls, path: Path | str) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while chunk := f.read(cls.CHUNK):
                h.update(chunk)
        return h.hexdigest()
