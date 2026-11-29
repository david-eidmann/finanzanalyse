"""The comparison key of a tag: 'Gärtnerei' = 'gaertnerei' = 'gärtnerei' -> 'gaertnerei'.
TextFolding.key (the one German folding: ä/ö/ü -> ae/oe/ue, ß -> ss, other diacritics dropped, no
case), then whitespace and '_' -> '-', only a-z, 0-9 and '-' kept (runs of '-' collapsed, none at
either end)."""
from __future__ import annotations

import re

from ...core.text_folding import TextFolding
from .tag_error import TagError


class TagKey:
    @classmethod
    def of(cls, text: str) -> str:
        s = re.sub(r"[\s_]+", "-", TextFolding.key(text))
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
