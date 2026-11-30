"""The text of a PDF as lines with positions, page by page - what the statement parsers read."""
from __future__ import annotations

import dataclasses

from .pdf_line import PdfLine


@dataclasses.dataclass(frozen=True)
class PdfDocument:
    name: str                              # file name, for messages
    pages: tuple[tuple[PdfLine, ...], ...]

    def lines(self) -> list[PdfLine]:
        return [line for page in self.pages for line in page]

    def text(self) -> str:
        """plain text, one printed line per text line (for detection and messages)"""
        return "\n".join(line.text for line in self.lines())
