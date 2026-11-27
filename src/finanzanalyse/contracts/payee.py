"""How the provider shows up in bank bookings ([[zahlungsempfaenger]] in akte.toml): IBAN,
creditor id (Gläubiger-ID), mandate reference, a case-insensitive regex on the name."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Payee:
    iban: str | None = None
    creditor_id: str | None = None
    mandate_reference: str | None = None
    name_pattern: str | None = None

    def __post_init__(self):
        if not any((self.iban, self.creditor_id, self.mandate_reference, self.name_pattern)):
            raise ValueError("a payee needs at least one of iban, creditor_id, mandate_reference, name_pattern")

    @staticmethod
    def normalize_iban(text: str) -> str:
        """'DE89 3704 ...' -> 'DE8937040...'; raises ValueError when the check digits are wrong"""
        iban = re.sub(r"\s+", "", text).upper()
        if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", iban):
            raise ValueError(f"{text!r} ist keine IBAN")
        digits = "".join(str(int(c, 36)) for c in iban[4:] + iban[:4])
        if int(digits) % 97 != 1:
            raise ValueError(f"{text!r}: Prüfziffer der IBAN stimmt nicht")
        return iban

    @staticmethod
    def normalize_creditor_id(text: str) -> str:
        cid = re.sub(r"\s+", "", text).upper()
        if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{3}[A-Z0-9]{1,28}", cid):
            raise ValueError(f"{text!r} ist keine Gläubiger-ID (z. B. DE98ZZZ09999999999)")
        return cid
