"""What the banking module says about one file (BankFileRecognition): one of its bank files it can
import, a bank file it cannot import, or no bank file of its formats."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True)
class BankFileVerdict:
    IMPORTABLE, NOT_IMPORTABLE, NO_BANK_FILE = "importierbar", "Bankdatei, nicht importierbar", "keine Bankdatei"

    kind: str
    label: str = ""        # the format ('Sparkasse CSV-CAMT (17/18 Spalten)'), when recognised
    reason: str = ""       # why not importable, or why it is no bank file (German, for Gunnar)

    @property
    def is_bank_file(self) -> bool:
        """banking recognises it: it goes to the bank import or stays - never anywhere else"""
        return self.kind != self.NO_BANK_FILE

    def to_dict(self) -> dict:
        return {"art": self.kind, "format": self.label or None, "grund": self.reason or None}
