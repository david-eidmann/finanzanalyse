"""The kind words of a paper that make a near copy of another paper a different paper: a reminder
repeats the invoice, a credit note or correction repeats the order - same sender, same numbers, nearly
the same text. Read from the title and the first lines of the transcript (PaperText.head), folded; a
word counts when it contains the stem ('Zahlungserinnerung', 'Rechnungskorrektur', 'Stornorechnung')."""
from __future__ import annotations

import re

from ...core.text_folding import TextFolding
from .paper_text import PaperText


class PaperKind:
    STEMS = ("mahnung", "erinnerung", "gutschrift", "korrektur", "storno")
    _WORD = re.compile(r"[^\W_]+")

    @classmethod
    def of(cls, title: str, text: PaperText) -> frozenset[str]:
        words = set(cls._WORD.findall(TextFolding.key(title or ""))) | text.head
        return frozenset(stem for stem in cls.STEMS if any(stem in w for w in words))
