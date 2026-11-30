"""One file of an inbox that the banking module recognised (BankFileRecognition) - or could not even
read: it goes to the bank import or stays where it is, never to the document intake."""
from __future__ import annotations

import dataclasses
from pathlib import Path

from ..banking.bank_file_verdict import BankFileVerdict
from ..banking.file_import_result import FileImportResult


@dataclasses.dataclass
class InboxBankFile:
    path: Path
    verdict: BankFileVerdict | None          # None: the file could not be read (error says why)
    result: FileImportResult | None = None   # the import's (or its preview's) result
    error: str = ""                          # why it stays, when no import result says it

    @property
    def taken(self) -> bool:
        """imported now or before - in a run it has left the inbox; in a preview: it would be imported"""
        return self.result is not None and self.result.status in (
            FileImportResult.IMPORTED, FileImportResult.KNOWN, FileImportResult.WOULD_IMPORT)

    @property
    def stays_reason(self) -> str:
        """why it stays where it is ('' when taken)"""
        if self.taken:
            return ""
        if self.error:
            return self.error
        if self.result is not None:
            reason = self.result.reason or self.result.status
            prefix = f"{self.result.file_name}: "
            return reason[len(prefix):] if reason.startswith(prefix) else reason
        return self.verdict.reason if self.verdict is not None else ""
