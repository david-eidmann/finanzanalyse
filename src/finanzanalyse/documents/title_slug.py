"""Kurztitel of a file name: 'Beitragsrechnung 2027 (Kfz) – DA-X' -> 'beitragsrechnung-2027-kfz-da-x'.
Rules: umlauts ä/ö/ü -> ae/oe/ue, ß -> ss, other accents dropped, lower case, every run of other
characters becomes one '-', no '-' at either end, at most 60 characters (cut at a '-')."""
from __future__ import annotations

import re
import unicodedata


class TitleSlug:
    MAX_LENGTH = 60
    PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    _UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "ae", "Ö": "oe", "Ü": "ue", "ß": "ss",
                              "ẞ": "ss"})

    @classmethod
    def make(cls, text: str) -> str:
        """the slug; raises ValueError when nothing usable is left"""
        s = (text or "").translate(cls._UMLAUTS)
        s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower()
        s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
        if len(s) > cls.MAX_LENGTH:
            cut = s[:cls.MAX_LENGTH + 1]
            s = cut[:cut.rfind("-")] if "-" in cut else s[:cls.MAX_LENGTH]
            s = s.strip("-")
        if not s:
            raise ValueError(f"Titel {text!r}: keine Buchstaben oder Ziffern")
        return s

    @classmethod
    def is_valid(cls, slug: str) -> bool:
        return len(slug) <= cls.MAX_LENGTH and bool(cls.PATTERN.match(slug))
