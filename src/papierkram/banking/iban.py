"""IBAN helpers: normalising, checksum, the account number inside a German IBAN."""
from __future__ import annotations

import re


class Iban:
    _SHAPE = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$")

    @staticmethod
    def normalize(text: str | None) -> str | None:
        """upper case without spaces; None for an empty text"""
        s = re.sub(r"\s+", "", text or "").upper()
        return s or None

    @classmethod
    def is_valid(cls, iban: str | None) -> bool:
        """shape and ISO 7064 mod 97 checksum"""
        if not iban or not cls._SHAPE.match(iban):
            return False
        moved = iban[4:] + iban[:4]
        digits = "".join(str(int(ch, 36)) for ch in moved)
        return int(digits) % 97 == 1

    @classmethod
    def german_account_number(cls, iban: str) -> str | None:
        """'DE..BLZ(8)KONTO(10)' -> account number without leading zeros; None if not German"""
        if not (cls.is_valid(iban) and iban.startswith("DE") and len(iban) == 22):
            return None
        return iban[12:].lstrip("0") or "0"

    @staticmethod
    def german_bank_code(iban: str) -> str:
        return iban[4:12]

    @staticmethod
    def from_german(bank_code: str, account_number: str) -> str:
        """the German IBAN of a bank code (BLZ) and account number"""
        if not (re.fullmatch(r"\d{8}", bank_code) and re.fullmatch(r"\d{1,10}", account_number)):
            raise ValueError(f"BLZ {bank_code!r} / Konto {account_number!r}")
        bban = bank_code + account_number.zfill(10)
        check = 98 - int(bban + "131400") % 97  # 'DE' = 13 14, check digits 00
        return f"DE{check:02d}{bban}"
