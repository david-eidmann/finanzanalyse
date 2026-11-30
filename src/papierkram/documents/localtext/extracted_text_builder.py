"""Assembles an ExtractedText the same way for every reader: text blocks and tables in order (joined by
an empty line), the head rows of every table (LocalTextLimits.HEAD_ROWS), notes, the cut (TextCut). A
reader without any readable text gets the one error 'enthält keinen lesbaren Text'."""
from __future__ import annotations

from ..transcription.errors import UnreadableDocumentError
from .extracted_text import ExtractedText
from .local_text_limits import LocalTextLimits
from .markdown_table import MarkdownTable
from .text_cut import TextCut


class ExtractedTextBuilder:
    def __init__(self, name: str):
        self.name = name
        self._blocks: list[str] = []
        self._heads: list[tuple[tuple[str, ...], ...]] = []
        self._notes: list[str] = []

    @property
    def blocks(self) -> list[str]:
        return list(self._blocks)

    @property
    def block_count(self) -> int:
        return len(self._blocks)

    def text(self, block: str) -> None:
        block = block.strip()
        if block:
            self._blocks.append(block)

    def table(self, rows) -> bool:
        """a table as a block of its own (and its head for the bank rule); False when it is empty"""
        cleaned = MarkdownTable.clean(rows, self.name)
        self._head(cleaned)
        rendered = MarkdownTable.render_clean(cleaned)
        self.text(rendered)
        return bool(rendered)

    def head(self, rows) -> None:
        """the head of a table whose text goes elsewhere (inside a cell, a rendered page)"""
        self._head(MarkdownTable.clean(rows, self.name))

    def adopt_heads(self, other: "ExtractedTextBuilder") -> None:
        self._heads.extend(other._heads)

    def note(self, note: str) -> None:
        self._notes.append(note)

    def build(self, parts: int | None = None, empty: str = "enthält keinen lesbaren Text") -> ExtractedText:
        text = "\n\n".join(self._blocks).strip()
        if not text:
            raise UnreadableDocumentError(f"{self.name}: {empty}")
        text, total, cut_note = TextCut.apply(text + "\n")
        notes = self._notes + ([cut_note] if cut_note else [])
        return ExtractedText(text=text, table_heads=tuple(self._heads), parts=parts, total_chars=total,
                             notes=tuple(notes))

    def _head(self, cleaned: list[list[str]]) -> None:
        if cleaned:
            self._heads.append(tuple(tuple(row) for row in cleaned[:LocalTextLimits.HEAD_ROWS]))
