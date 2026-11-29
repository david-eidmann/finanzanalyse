"""The comparison key of a tag: 'Gärtnerei' = 'gaertnerei' = 'gärtnerei' -> 'gaertnerei'.
NFKC, casefold, ä/ö/ü -> ae/oe/ue, ß -> ss, other diacritics dropped, whitespace and '_' -> '-',
only a-z, 0-9 and '-' kept (runs of '-' collapsed, none at either end)."""
from __future__ import annotations

import re
import unicodedata

from .tag_error import TagError


class TagKey:
    _UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})

    @classmethod
    def of(cls, text: str) -> str:
        s = unicodedata.normalize("NFKC", str(text)).casefold().translate(cls._UMLAUTS)
        s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
        s = re.sub(r"[\s_]+", "-", s)
        s = re.sub(r"[^a-z0-9-]", "", s)
        s = re.sub(r"-{2,}", "-", s).strip("-")
        if not s:
            raise TagError(f"Schlagwort {text!r}: keine Buchstaben oder Ziffern")
        return s

    @classmethod
    def is_valid(cls, text: str) -> bool:
        try:
            cls.of(text)
        except TagError:
            return False
        return True
