"""Rows of cell texts -> a Markdown table.

Rules: the first row is the header; '|' is escaped as '\\|'; a line break inside a cell becomes a space;
completely empty rows and trailing empty columns are dropped; the rows are padded to one width; no rows
-> ''. One column only -> plain lines instead of a table. clean() gives the same rows as lists of
stripped texts (what the bank rule gets as table head). A table of more than MAX_CELLS cells is refused
(a sheet that claims a million rows of 16 000 columns)."""
from __future__ import annotations

from ..transcription.errors import DocumentTooLargeError


class MarkdownTable:
    MAX_CELLS = 20_000_000

    @classmethod
    def clean(cls, rows, name: str = "") -> list[list[str]]:
        cells = [[cls._cell(c) for c in row] for row in rows]
        cells = [row for row in cells if any(row)]
        if not cells:
            return []
        width = max(max(i for i, c in enumerate(row) if c) for row in cells) + 1
        if width * len(cells) > cls.MAX_CELLS:
            raise DocumentTooLargeError(f"{name or 'Tabelle'}: Tabelle zu groß ({len(cells)} Zeilen x {width} Spalten)")
        return [row[:width] + [""] * (width - len(row)) for row in cells]

    @classmethod
    def render(cls, rows, name: str = "") -> str:
        return cls.render_clean(cls.clean(rows, name))

    @classmethod
    def render_clean(cls, cleaned: list[list[str]]) -> str:
        if not cleaned:
            return ""
        if len(cleaned[0]) == 1:
            return "\n".join(row[0] for row in cleaned)
        lines = [cls._line(cleaned[0]), "| " + " | ".join(["---"] * len(cleaned[0])) + " |"]
        lines += [cls._line(row) for row in cleaned[1:]]
        return "\n".join(lines)

    @staticmethod
    def _cell(value) -> str:
        return " ".join(str(value).split()) if value is not None else ""

    @staticmethod
    def _line(row: list[str]) -> str:
        return "| " + " | ".join(c.replace("|", "\\|") for c in row) + " |"
