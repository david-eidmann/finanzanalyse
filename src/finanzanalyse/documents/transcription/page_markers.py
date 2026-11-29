"""The page markers of a transcript ('<!-- Seite N -->' on a line of its own, one per page, also
page 1): written by the local text extractor, demanded from the model by the prompt, and checked
against the page count known locally - a transcript that lacks pages must never be stored as
complete."""
from __future__ import annotations

import re


class PageMarkers:
    FORMAT = "<!-- Seite {} -->"
    PATTERN = re.compile(r"^[ \t]*<!--\s*Seite\s+(\d+)\s*-->[ \t]*$", re.MULTILINE)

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
        return [n for n in range(1, pages + 1) if n not in found]
