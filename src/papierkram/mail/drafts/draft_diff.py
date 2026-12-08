"""The changed sentences between two texts of a draft (difflib over DraftText.sentences): '- ' a sentence that
went, '+ ' one that came. Never the whole text: lines() is capped and ends with a count of the rest; a very long
sentence is cut."""
from __future__ import annotations

import difflib

from .draft_text import DraftText


class DraftDiff:
    MAX_LINES = 12
    MAX_SENTENCE = 300

    def __init__(self, before: str, after: str):
        self.before = DraftText.sentences(before)
        self.after = DraftText.sentences(after)

    def changes(self) -> list[str]:
        """every changed sentence, in text order"""
        result = []
        matcher = difflib.SequenceMatcher(None, self.before, self.after, autojunk=False)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag in ("replace", "delete"):
                result += ["- " + self._cut(s) for s in self.before[i1:i2]]
            if tag in ("replace", "insert"):
                result += ["+ " + self._cut(s) for s in self.after[j1:j2]]
        return result

    @classmethod
    def capped(cls, changes: list[str], limit: int = MAX_LINES) -> tuple[list[str], int]:
        """(at most limit lines, how many more there are)"""
        return changes[:limit], max(0, len(changes) - limit)

    @classmethod
    def _cut(cls, sentence: str) -> str:
        return sentence if len(sentence) <= cls.MAX_SENTENCE else sentence[: cls.MAX_SENTENCE - 1] + "…"
