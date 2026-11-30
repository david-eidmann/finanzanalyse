"""Text comparison of two versions of a booking (two exports, CSV against PDF): the fingerprint
says 'same text', the similarity pairs bookings of one day and amount whose text differs."""
from __future__ import annotations

import difflib
import re
from typing import Mapping


class BookingText:
    # fields that identify a booking's content; reference columns are left out on purpose, the
    # bank has moved values between 'Kundenreferenz' and 'Sammlerreferenz' between two exports
    FINGERPRINT_FIELDS = ("booking_text", "purpose", "counterparty_name", "counterparty_iban")

    @staticmethod
    def normalize(text: str | None) -> str:
        """lower case, letters and digits only (spaces, punctuation, line wraps of a PDF vanish)"""
        return re.sub(r"[^0-9a-zäöüß]+", "", (text or "").lower())

    @classmethod
    def fingerprint(cls, fields: Mapping) -> str:
        return "|".join(cls.normalize(fields[name]) for name in cls.FINGERPRINT_FIELDS)

    @classmethod
    def similarity(cls, a: Mapping, b: Mapping) -> float:
        """0..1, how alike the texts of two versions are"""
        left = "".join(cls.normalize(a[name]) for name in cls.FINGERPRINT_FIELDS)
        right = "".join(cls.normalize(b[name]) for name in cls.FINGERPRINT_FIELDS)
        if not left and not right:
            return 1.0
        return difflib.SequenceMatcher(None, left, right, autojunk=False).ratio()
