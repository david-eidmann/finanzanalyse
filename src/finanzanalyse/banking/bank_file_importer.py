"""Base class of the importers: one subclass per file format (docs/banking.md, "Formate")."""
from __future__ import annotations

import csv
from pathlib import Path

from .bank_file_error import BankFileError
from .parsed_file import ParsedFile


class BankFileImporter:
    FORMAT: str = ""          # import_file.format
    SOURCE: str = "csv"       # bank_transaction.source of what it delivers
    CONTENT_RANK: int = 0     # whose field content wins for the same booking (higher wins)
    LABEL: str = ""           # German name for messages
    SNIFF_BYTES = 8192

    @classmethod
    def sniff(cls, head: bytes) -> bool:
        """True if the first bytes of a file are this format"""
        raise NotImplementedError

    def parse(self, path: Path) -> ParsedFile:
        raise NotImplementedError

    # --- helpers for delimited text ----------------------------------------------------
    @classmethod
    def decode(cls, path: Path, encoding: str) -> str:
        return cls.decode_bytes(path, path.read_bytes(), encoding)

    @staticmethod
    def decode_bytes(path: Path, data: bytes, encoding: str) -> str:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError as e:
            raise BankFileError(f"{path.name}: nicht im erwarteten Zeichensatz {encoding} "
                                f"(Byte {e.start})") from None

    @staticmethod
    def split_fields(line: str, delimiter: str = ";") -> list[str]:
        """one physical line as fields; a field spanning lines is not supported (no bank does it)"""
        rows = list(csv.reader([line], delimiter=delimiter, strict=True))
        return rows[0] if rows else []

    @staticmethod
    def optional(text: str | None, empty: tuple[str, ...] = ("",)) -> str | None:
        """stripped text, None for empty values (and for the given placeholders such as 'n/a')"""
        s = (text or "").strip()
        return None if s in empty else s
