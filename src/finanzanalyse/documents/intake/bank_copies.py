"""The bank rule protects the bytes, not only the path (review M3): a file for the API is refused when its
sha256 is
(a) the content of a file the same run refuses as a bank document - every file below a whole bank
    folder, the refused files of a mixed one (BankStatementGuard.is_refused_bank_file; a folder intake
    finds and hashes those first, so the order of the tree does not matter) - "Kopie einer
    Bankunterlage"; a copy of a file a mixed folder releases is not refused, or
(b) a raw file the bank import has stored (any route: folder, drop zone, mail attachment) - asked of
    the banking module through BankingRepository.import_file_by_sha, never by SQL into its tables.
The refused file itself is not "a copy of itself": it is refused in its own turn by BankStatementGuard.
A file that goes nowhere but the local transcriber (--lokal, lokal/) is not checked: nothing is sent."""
from __future__ import annotations

import os
from pathlib import Path

from ...banking.repository import BankingRepository
from .bank_statement_error import BankStatementError
from .bank_statement_guard import BankStatementGuard


class BankCopies:
    def __init__(self, banking: BankingRepository):
        self.banking = banking
        self._in_bank_folders: dict[str, tuple[str, str]] = {}   # sha256 -> (the refused file shown, its key)

    def note_bank_folder_file(self, sha256: str, shown: str, path: Path | str) -> None:
        self._in_bank_folders.setdefault(sha256, (shown, self._key(path)))

    def check(self, sha256: str, name: str, path: Path | str) -> None:
        original = self._in_bank_folders.get(sha256)
        if original is not None and original[1] != self._key(path):
            raise BankStatementError(f"{name}: Kopie einer Bankunterlage (gleicher Inhalt wie {original[0]}) - "
                                     f"{BankStatementGuard.ONLY_LOCAL}")
        known = self.banking.import_file_by_sha(sha256)
        if known is not None:
            raise BankStatementError(f"{name}: Kopie einer vom Bankimport abgelegten Datei "
                                     f"({known['original_name']}) - {BankStatementGuard.ONLY_LOCAL}")

    @staticmethod
    def _key(path: Path | str) -> str:
        return os.path.normcase(os.path.abspath(path))
