"""A reference value (Kundennummer, Rechnungsnummer, ...) folded for comparison: letters and digits
only, case-free ('R 42/2026' = 'r422026'). A key of at least STRONG_LENGTH characters is strong
enough to tie two files to the same paper."""
from __future__ import annotations

import re

from ...core.text_folding import TextFolding


class ReferenceKey:
    STRONG_LENGTH = 5
    _WORD = re.compile(r"[^\W_]+")

    @classmethod
    def of(cls, value: str) -> str:
        return "".join(cls._WORD.findall(TextFolding.key(value or "")))

    @classmethod
    def is_strong(cls, key: str) -> bool:
        return len(key) >= cls.STRONG_LENGTH
