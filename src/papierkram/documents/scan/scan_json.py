"""The JSON files of the scan pipeline: canonical form (UTF-8, sorted keys, one trailing newline), written
through AtomicWriter, read strictly - a file that cannot be read or is no object is a ScanError naming it."""
from __future__ import annotations

import json
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from .scan_error import ScanError


class ScanJson:
    @staticmethod
    def text(data) -> str:
        return json.dumps(data, ensure_ascii=False, sort_keys=True, indent=1) + "\n"

    @classmethod
    def write(cls, path: Path, data) -> Path:
        return AtomicWriter(path).write_text(cls.text(data))

    @staticmethod
    def read(path: Path) -> dict:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise ScanError(f"{path}: nicht lesbar ({e})") from None
        if not isinstance(data, dict):
            raise ScanError(f"{path}: kein JSON-Objekt")
        return data

    @staticmethod
    def fields(data: dict, required: tuple[str, ...], where: str, optional: tuple[str, ...] = ()) -> dict:
        """exactly the expected keys, else ScanError with the file and the keys"""
        missing = [k for k in required if k not in data]
        unknown = sorted(set(data) - set(required) - set(optional))
        if missing or unknown:
            raise ScanError(f"{where}: fehlende Schlüssel {missing}, unbekannte Schlüssel {unknown}")
        return data
