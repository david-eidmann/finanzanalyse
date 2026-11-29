"""The page markers of a transcript ('<!-- Seite N -->', one per page, also page 1): written by the
local text extractor, demanded from the model by the prompt, and checked against the page count known
locally - a transcript that lacks pages must never be stored as complete.

The check reads what the model may harmlessly vary: any case ('seite'), 'Seite 1 von 3' or
'Seite 1/3', spaces, a marker inside other text on the line (a table row). A one-page document or
an image whose transcript has no marker at all is complete - there is no page that could be
missing. A multi-page transcript without a marker for some page is incomplete."""
from __future__ import annotations

import re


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
