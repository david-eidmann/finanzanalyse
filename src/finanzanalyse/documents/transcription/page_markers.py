"""The page markers of a transcript ('<!-- Seite N -->', one per page, also page 1): written by the
local text extractor, demanded from the model by the prompt, and checked against the page count known
locally - a transcript that lacks pages must never be stored as complete.

The check reads what the model may harmlessly vary: any case ('seite'), 'Seite 1 von 3' or
'Seite 1/3', spaces, a marker inside other text on the line (a table row). A one-page document or
an image whose transcript has no marker at all is complete - there is no page that could be
missing. A multi-page transcript without a marker for some page is incomplete.

Page ranges (a long document in several calls): the markers carry the page numbers of the whole
document; one part must have every marker of its range; pages it wrote outside its range are cut
off (outside, within) - the part that owns them writes them. A PDF whose
page count is not known locally must have the markers 1..k without a gap (contiguous -> k)."""
from __future__ import annotations

import re

from .page_range import PageRange


class PageMarkers:
    FORMAT = "<!-- Seite {} -->"
    PATTERN = re.compile(r"<!--\s*seite\s+(\d+)(?:\s*(?:von|/)\s*\d+)?\s*-->", re.IGNORECASE)

    @classmethod
    def marker(cls, number: int) -> str:
        return cls.FORMAT.format(number)

    @classmethod
    def found(cls, text: str) -> set[int]:
        return {int(m.group(1)) for m in cls.PATTERN.finditer(text)}

    @classmethod
    def missing(cls, text: str, pages: int) -> list[int]:
        """the page numbers 1..pages without a marker"""
        found = cls.found(text)
        if pages == 1 and not found:
            return []
        return [n for n in range(1, pages + 1) if n not in found]

    @classmethod
    def missing_in(cls, text: str, page_range: PageRange) -> list[int]:
        """the page numbers of the range without a marker (a part always needs its markers)"""
        found = cls.found(text)
        return [n for n in page_range.numbers() if n not in found]

    @classmethod
    def outside(cls, text: str, page_range: PageRange) -> list[int]:
        """marker numbers outside the range (a part that wrote pages of another part)"""
        return sorted(n for n in cls.found(text) if not page_range.first <= n <= page_range.last)

    @classmethod
    def within(cls, text: str, page_range: PageRange) -> str:
        """the text without the pages outside the range: a page runs from its marker to the next
        marker; text before the first marker stays"""
        matches = list(cls.PATTERN.finditer(text))
        if not matches:
            return text
        kept = [text[:matches[0].start()]]
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            if page_range.first <= int(m.group(1)) <= page_range.last:
                kept.append(text[m.start():end])
        trimmed = "".join(kept)
        return trimmed if trimmed.endswith("\n") else trimmed.rstrip() + "\n"

    @classmethod
    def contiguous(cls, text: str) -> int | None:
        """k when the markers are exactly 1..k (k >= 1), else None"""
        found = cls.found(text)
        if not found or found != set(range(1, max(found) + 1)):
            return None
        return max(found)

    @classmethod
    def page_lengths(cls, text: str | None, pages: int) -> list[int]:
        """characters per page 1..pages of a marked text (the local text layer); 0 for a page without
        a marker or text, all 0 without text"""
        lengths = [0] * pages
        if not text:
            return lengths
        matches = list(cls.PATTERN.finditer(text))
        for i, m in enumerate(matches):
            number = int(m.group(1))
            if 1 <= number <= pages:
                end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
                lengths[number - 1] += len(text[m.end():end].strip())
        return lengths
