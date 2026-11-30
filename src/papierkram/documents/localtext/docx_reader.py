"""Word documents (docx, docm): text of word/document.xml in document order.

Rules: paragraphs (text of w:t, tab, line break), headings by paragraph style (Heading/Überschrift/
Title/Titel + level -> '#'), deleted text (w:del) skipped, tables as Markdown tables (a nested table's
text goes into its cell), text boxes included once (the mc:Fallback copy is skipped). Headers and
footers (letterheads carry the sender) stand in FRONT under 'Kopf- und Fußzeilen:' (deduplicated),
footnotes and endnotes at the end under 'Fußnoten:'. Nothing of the file is followed or executed."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from pathlib import Path

from ..transcription.errors import UnreadableDocumentError
from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .local_text_reader import LocalTextReader
from .markdown_table import MarkdownTable
from .safe_xml import SafeXml
from .zip_parts import ZipParts


class DocxReader(LocalTextReader):
    HEADING = re.compile(r"^(heading|[üÜ]?berschrift|titel|title)\s*(\d*)$", re.IGNORECASE)
    SKIPPED = {"pPr", "rPr", "del", "moveFrom", "Fallback", "instrText", "delText"}
    CONTAINERS = {"sdt", "sdtContent", "customXml", "smartTag"}
    HEADER_PART = re.compile(r"^word/(header|footer)\d*\.xml$")
    MAIN = "word/document.xml"

    def read(self, path: Path) -> ExtractedText:
        builder = ExtractedTextBuilder(path.name)
        with ZipParts(path) as parts:
            if not parts.has(self.MAIN):
                raise UnreadableDocumentError(f"{path.name}: kein Word-Dokument ({self.MAIN} fehlt)")
            body = SafeXml.child(parts.xml(self.MAIN), "body")
            if body is None:
                raise UnreadableDocumentError(f"{path.name}: kein Word-Dokument (Textkörper fehlt)")
            builder.text(self._headers_and_footers(parts, builder))
            self._heads(body, builder)
            for kind, element in self._blocks(body):
                if kind == "p":
                    builder.text(self._paragraph(element))
                else:
                    builder.text(MarkdownTable.render(self._rows(element), path.name))
            builder.text(self._notes(parts))
        return builder.build()

    def _blocks(self, parent: ET.Element) -> Iterator[tuple[str, ET.Element]]:
        for child in parent:
            name = SafeXml.local(child.tag)
            if name in ("p", "tbl"):
                yield name, child
            elif name in self.CONTAINERS:
                yield from self._blocks(child)

    def _paragraph(self, p: ET.Element) -> str:
        parts: list[str] = []
        self._inline(p, parts)
        text = "".join(parts).strip()
        if not text:
            return ""
        level = self._heading_level(p)
        return f"{'#' * level} {text}" if level else text

    def _inline(self, element: ET.Element, out: list[str]) -> None:
        for child in element:
            name = SafeXml.local(child.tag)
            if name in self.SKIPPED:
                continue
            if name == "t":
                out.append(child.text or "")
            elif name == "tab":
                out.append("\t")
            elif name in ("br", "cr"):
                out.append("\n")
            elif name == "noBreakHyphen":
                out.append("-")
            else:
                if name == "p":
                    out.append("\n")
                self._inline(child, out)

    def _heading_level(self, p: ET.Element) -> int:
        properties = SafeXml.child(p, "pPr")
        style = SafeXml.child(properties, "pStyle") if properties is not None else None
        match = self.HEADING.match(SafeXml.attr(style, "val", "") or "") if style is not None else None
        if not match:
            return 0
        return min(int(match.group(2) or 1), 6) if match.group(1).lower() not in ("titel", "title") else 1

    def _heads(self, root: ET.Element, builder: ExtractedTextBuilder) -> None:
        """the head of EVERY table at any depth (the bank rule reads only these), however it is rendered"""
        for table in root.iter():
            if SafeXml.local(table.tag) == "tbl":
                builder.head(self._rows(table))

    def _rows(self, table: ET.Element) -> list[list[str]]:
        """rows on the real grid: a merged cell (gridSpan) is followed by empty cells for the columns it
        covers, gridBefore/gridAfter columns stay empty, so no value moves under another header"""
        rows = []
        for row in SafeXml.children(table, "tr"):
            properties = SafeXml.child(row, "trPr")
            before = SafeXml.child(properties, "gridBefore") if properties is not None else None
            cells = [""] * self._grid_value(before)
            for cell in SafeXml.children(row, "tc"):
                cells.append(self._cell(cell))
                cell_properties = SafeXml.child(cell, "tcPr")
                span = SafeXml.child(cell_properties, "gridSpan") if cell_properties is not None else None
                cells.extend([""] * (self._grid_value(span) - 1 if span is not None else 0))
            rows.append(cells)
        return rows

    @staticmethod
    def _grid_value(element: ET.Element | None) -> int:
        value = SafeXml.attr(element, "val", "") if element is not None else ""
        return min(int(value), 1000) if value and value.isdigit() else (0 if element is None else 1)

    def _cell(self, cell: ET.Element) -> str:
        texts = []
        for kind, element in self._blocks(cell):
            if kind == "p":
                texts.append(self._paragraph(element))
            else:
                texts.append(" ".join(c for row in self._rows(element) for c in row))
        return "\n".join(t for t in texts if t)

    def _headers_and_footers(self, parts: ZipParts, builder: ExtractedTextBuilder) -> str:
        lines: list[str] = []
        for name in sorted(n for n in parts.names() if self.HEADER_PART.match(n)):
            root = parts.xml(name)
            self._heads(root, builder)
            for kind, element in self._blocks(root):
                if kind == "p":
                    texts = [self._paragraph(element)]
                else:
                    texts = [c for row in self._rows(element) for c in row]
                lines += [t.replace("\n", " ") for t in texts if t and t not in lines]
        return "Kopf- und Fußzeilen:\n" + "\n".join(lines) if lines else ""

    def _notes(self, parts: ZipParts) -> str:
        lines = []
        for name, tag in (("word/footnotes.xml", "footnote"), ("word/endnotes.xml", "endnote")):
            if not parts.has(name):
                continue
            for note in SafeXml.children(parts.xml(name), tag):
                if SafeXml.attr(note, "type") in ("separator", "continuationSeparator", "continuationNotice"):
                    continue
                text = " ".join(self._paragraph(p).lstrip("# ") for kind, p in self._blocks(note) if kind == "p")
                if text.strip():
                    lines.append(f"- {text.strip()}")
        return "Fußnoten:\n" + "\n".join(lines) if lines else ""
