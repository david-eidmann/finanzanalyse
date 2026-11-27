"""Builds one scrollable HTML table. Cells: str is escaped, RawHtml passes through."""
from __future__ import annotations

from .html_text import HtmlText
from .raw_html import RawHtml


class HtmlTable:
    def __init__(self, headers: list[str], numeric: tuple[int, ...] = (), css: str = ""):
        self._headers = headers
        self._numeric = set(numeric)
        self._css = css
        self._rows: list[str] = []

    def add_row(self, cells: list, css: str | None = None) -> None:
        if len(cells) != len(self._headers):
            raise ValueError(f"table row has {len(cells)} cells, expected {len(self._headers)}")
        out = []
        for i, cell in enumerate(cells):
            out.append(HtmlText.el("td", cell, "num" if i in self._numeric else None))
        self._rows.append(str(HtmlText.el("tr", RawHtml("".join(out)), css)))

    def add_note_row(self, content, css: str = "subrow") -> None:
        """A row spanning all columns (e.g. price steps under a series)."""
        self._rows.append(str(HtmlText.el(
            "tr", HtmlText.el("td", content, colspan=len(self._headers)), css)))

    def __len__(self) -> int:
        return len(self._rows)

    def render(self) -> RawHtml:
        head = "".join(str(HtmlText.el("th", h, "num" if i in self._numeric else None))
                       for i, h in enumerate(self._headers))
        table = (f'<table class="{self._css}"><thead><tr>{head}</tr></thead>'
                 f'<tbody>{"".join(self._rows)}</tbody></table>')
        return RawHtml(f'<div class="scroll">{table}</div>')
