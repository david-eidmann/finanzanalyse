"""Visible text of an html page as Markdown-ish lines (the parser of HtmlReader).

Built on html.parser only: it loads nothing from outside and no URL is ever opened.
Skipped: script, style, noscript, template, svg, head (but <title> is kept), elements with the hidden
attribute or an inline style that hides them (display:none, visibility:hidden, mso-hide:all).
Layout: block elements end lines; br; h1-h6 -> '#'; li -> '- '; a link gives its text, an image nothing;
whitespace is collapsed, at most one empty line in a row. Tables: a table that holds another table is
layout - its cells are ordinary text; a table without an inner table and with at least 2 rows and 2
columns is a Markdown table (also collected in `tables` for the bank rule); any other table is text
lines. `visible` counts the non-space characters of the visible text (title not counted)."""
from __future__ import annotations

import re
from html.parser import HTMLParser

from .html_table_frame import HtmlTableFrame
from .markdown_table import MarkdownTable


class HtmlTextParser(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source",
            "track", "wbr"}
    SKIPPED = {"script", "style", "noscript", "template", "svg", "head"}
    BLOCKS = {"p", "div", "section", "article", "aside", "header", "footer", "nav", "main", "ul", "ol", "li",
              "dl", "dt", "dd", "blockquote", "pre", "form", "fieldset", "figure", "figcaption", "address",
              "center", "hr", "body", "h1", "h2", "h3", "h4", "h5", "h6", "table"}
    SPACED = {"p", "ul", "ol", "dl", "blockquote", "pre", "table", "hr", "h1", "h2", "h3", "h4", "h5", "h6"}
    HIDING = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|mso-hide\s*:\s*all", re.IGNORECASE)
    INVISIBLE = re.compile("[­͏​-‏  ⁠﻿]")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.visible = 0
        self.tables: list[list[list[str]]] = []
        self._root: list[str] = []
        self._buffer: list[str] = []
        self._prefix = ""
        self._stack: list[tuple[str, bool, HtmlTableFrame | None]] = []
        self._skipping = 0
        self._tables: list[HtmlTableFrame] = []
        self._in_title = False

    # ---- result --------------------------------------------------------------------------------------
    def lines(self) -> list[str]:
        self.close()
        while self._stack:
            self._close_entry(self._stack.pop())
        self._flush()
        lines = []
        for line in self._root:
            if line or (lines and lines[-1]):
                lines.append(line)
        while lines and not lines[-1]:
            lines.pop()
        return lines

    # ---- parser callbacks ----------------------------------------------------------------------------
    def handle_starttag(self, tag, attrs):
        if tag == "title" and not any(entry[0] == "svg" for entry in self._stack):
            self._in_title = True
        if tag in self.VOID:
            if not self._skipping:
                if tag == "br":
                    self._flush()
                elif tag == "hr":
                    self._blank()
            return
        if tag == "body":
            self._pop_to("head")
        hidden = tag in self.SKIPPED or any(
            k == "hidden" or (k == "style" and v and self.HIDING.search(v)) for k, v in attrs)
        table = None
        if not (self._skipping or hidden):
            table = self._open_structure(tag, dict(attrs))
        self._stack.append((tag, hidden, table))
        if hidden:
            self._skipping += 1

    def handle_startendtag(self, tag, attrs):
        if tag in self.VOID:
            self.handle_starttag(tag, attrs)
        # a self-closing non-void tag (<div/>) has no content: nothing to open

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.VOID:
            return
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                while len(self._stack) > index:
                    self._close_entry(self._stack.pop())
                return

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self._skipping:
            return
        data = self.INVISIBLE.sub("", data)
        self.visible += sum(1 for c in data if not c.isspace())
        self._buffer.append(data)

    # ---- structure -----------------------------------------------------------------------------------
    @staticmethod
    def _span(value) -> int:
        value = (value or "").strip()
        return int(value) if value.isdigit() else 1

    def _open_structure(self, tag: str, attrs: dict) -> HtmlTableFrame | None:
        if tag == "table":
            if self._tables:
                self._tables[-1].has_inner = True
            self._blank()
            table = HtmlTableFrame()
            self._tables.append(table)
            return table
        if tag in ("tr", "td", "th") and self._tables:
            self._flush()
            if tag == "tr":
                self._tables[-1].open_row()
            else:
                self._tables[-1].open_cell(self._span(attrs.get("colspan")), self._span(attrs.get("rowspan")))
            return None
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._blank()
            self._prefix = "#" * int(tag[1]) + " "
        elif tag == "li":
            self._flush()
            self._prefix = "- "
        elif tag in self.SPACED:
            self._blank()
        elif tag in self.BLOCKS:
            self._flush()
        return None

    def _close_entry(self, entry: tuple[str, bool, HtmlTableFrame | None]) -> None:
        tag, hidden, table = entry
        if hidden:
            self._skipping -= 1
            return
        if self._skipping:
            return
        if table is not None:
            self._close_table(table)
        elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._blank()
            self._prefix = ""
        elif tag == "li":
            self._flush()
            self._prefix = ""
        elif tag in self.SPACED:
            self._blank()
        elif tag in self.BLOCKS or tag in ("td", "th", "tr"):
            self._flush()

    def _pop_to(self, tag: str) -> None:
        if any(entry[0] == tag for entry in self._stack):
            self.handle_endtag(tag)

    def _close_table(self, table: HtmlTableFrame) -> None:
        self._flush()
        self._tables.pop()
        texts = [[" ".join(cell) for cell in row] for row in table.rows]
        out = self._target()
        out.extend(table.stray)
        head = MarkdownTable.clean(texts)
        if head:                       # EVERY table is reported (layout or data, any depth), as read
            self.tables.append(head)
        if table.has_inner:
            for row in table.rows:
                for cell in row:
                    out.extend(cell)
        elif len(table.rows) >= 2 and table.columns >= 2:
            out.extend(MarkdownTable.render_clean(head).split("\n"))
        else:
            for row in texts:
                line = " ".join(t for t in row if t)
                if line:
                    out.append(line)
        out.append("")

    # ---- lines ---------------------------------------------------------------------------------------
    def _target(self) -> list[str]:
        if self._tables:
            return self._tables[-1].lines
        return self._root

    def _flush(self) -> None:
        text = " ".join("".join(self._buffer).split())
        self._buffer = []
        if text:
            self._target().append(self._prefix + text)
            self._prefix = ""

    def _blank(self) -> None:
        self._flush()
        target = self._target()
        if target and target[-1]:
            target.append("")
