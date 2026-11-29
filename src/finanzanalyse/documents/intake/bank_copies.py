"""The bank rule protects the bytes, not only the path (review M3): a file for the API is refused when its
sha256 is
(a) the content of a file below a bank folder of the same run (a folder intake hashes those first, so
    the order of the tree does not matter) - "Kopie einer Bankunterlage", or
(b) a raw file the bank import has stored (any route: folder, drop zone, mail attachment) - asked of
    the banking module through BankingRepository.import_file_by_sha, never by SQL into its tables.
A file that goes nowhere but the local transcriber (--lokal, lokal/) is not checked: nothing is sent."""
from __future__ import annotations

from ...banking.repository import BankingRepository
from .bank_statement_error import BankStatementError
from .bank_statement_guard import BankStatementGuard


class BankCopies:
    def __init__(self, banking: BankingRepository):
        self.banking = banking
        self._in_bank_folders: dict[str, str] = {}       # sha256 -> the file below a bank folder (shown)

    def note_bank_folder_file(self, sha256: str, shown: str) -> None:
        self._in_bank_folders.setdefault(sha256, shown)

    def check(self, sha256: str, name: str) -> None:
        original = self._in_bank_folders.get(sha256)
        if original is not None:
            raise BankStatementError(f"{name}: Kopie einer Bankunterlage (gleicher Inhalt wie {original}) - "
                                     f"{BankStatementGuard.ONLY_LOCAL}")
        known = self.banking.import_file_by_sha(sha256)
        if known is not None:
            raise BankStatementError(f"{name}: Kopie einer vom Bankimport abgelegten Datei "
                                     f"({known['original_name']}) - {BankStatementGuard.ONLY_LOCAL}")
