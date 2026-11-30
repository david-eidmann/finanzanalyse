"""The excerpts a name classification call gets instead of the document: per hit of a listed name the
line it stands in (at most MAX_CHARS characters; a longer line - an HTML mail without breaks - is cut
to MAX_CHARS around the hit, without neighbours) with the end of the line before and the start of the
line after (MAX_CHARS / 2 each), the same excerpt only once (quoted replies repeat it), at most
MAX_EXCERPTS per case, in the order of the text."""
from __future__ import annotations

from typing import Iterable

from ..core.text_folding import TextFolding
from .name_pattern import NamePattern


class NameExcerpts:
    MAX_CHARS = 300
    MAX_EXCERPTS = 8

    @classmethod
    def of(cls, texts: Iterable[str], patterns: Iterable[NamePattern]) -> tuple[str, ...]:
        patterns = tuple(patterns)
        found: list[str] = []
        for text in texts:
            lines = (text or "").split("\n")
            for index, line in enumerate(lines):
                folded = TextFolding.key(line)
                hit = next((m for p in patterns if (m := p.regex.search(folded)) is not None), None)
                if hit is None:
                    continue
                excerpt = cls._around(lines, index, line, folded, hit.start())
                if excerpt and excerpt not in found:
                    found.append(excerpt)
                if len(found) >= cls.MAX_EXCERPTS:
                    return tuple(found)
        return tuple(found)

    @classmethod
    def _around(cls, lines: list[str], index: int, line: str, folded: str, at: int) -> str:
        half = cls.MAX_CHARS // 2
        if len(line) > cls.MAX_CHARS:       # folding changes lengths a little: the position scaled back
            middle = at * len(line) // max(len(folded), 1)
            start = max(0, middle - half)
            return line[start:start + cls.MAX_CHARS].strip()
        before = lines[index - 1].strip() if index > 0 else ""
        after = lines[index + 1].strip() if index + 1 < len(lines) else ""
        return "\n".join(t for t in (before[-half:], line.strip(), after[:half]) if t)
