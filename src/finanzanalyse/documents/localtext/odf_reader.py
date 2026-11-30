"""OpenDocument files (odt, ods, odp): text of content.xml, by the kind of body (text, spreadsheet,
presentation).

Rules: an encrypted file (META-INF/manifest.xml with encryption-data) is a PasswordProtectedDocumentError.
Text: headings (outline level -> '#'), paragraphs (spaces, tabs, line breaks; the paragraphs of a text box
anchored in a paragraph each on their own line), lists ('- '), tables as
Markdown tables (a nested table's text goes into its cell); tracked changes' deleted text and comments
are not read. Spreadsheet: one table per sheet with PartMarkers.sheet, the cell text is the displayed
text (text:p). Presentation: PartMarkers.slide per draw:page, notes under 'Notizen:'.
Repeated cells and rows (number-columns-repeated / number-rows-repeated) are never materialised when
they are empty - a sheet may claim a million empty rows - and a repeated cell or row WITH content over
MAX_REPEAT is refused."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from ..transcription.errors import DocumentTooLargeError, PasswordProtectedDocumentError, UnreadableDocumentError
from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .local_text_reader import LocalTextReader
from .part_markers import PartMarkers
from .safe_xml import SafeXml
from .zip_parts import ZipParts


class OdfReader(LocalTextReader):
    MAX_REPEAT = 10_000
    SKIPPED = {"tracked-changes", "annotation", "annotation-end", "sequence-decls", "variable-decls",
               "user-field-decls", "forms", "note-citation", "change-start", "change-end", "change"}
    # paragraphs inside a paragraph (a text box: text:p > draw:frame > draw:text-box > text:p) each keep
    # their own line; the cells of a table there are separated by a space
    NESTED_BLOCKS = {"p", "h", "list-item", "table-row"}
    BOUNDARY = "\x00"  # marks such a nested block while collecting (no XML text holds it)
    VALUE_ATTRIBUTES = ("string-value", "date-value", "time-value", "value", "boolean-value")

    def read(self, path: Path) -> ExtractedText:
        builder = ExtractedTextBuilder(path.name)
        with ZipParts(path) as parts:
            if parts.has("META-INF/manifest.xml") and b"encryption-data" in parts.read("META-INF/manifest.xml"):
                raise PasswordProtectedDocumentError(f"{path.name}: mit Passwort geschützt (verschlüsseltes OpenDocument)")
            if not parts.has("content.xml"):
                raise UnreadableDocumentError(f"{path.name}: kein OpenDocument (content.xml fehlt)")
            root = parts.xml("content.xml")
        body = SafeXml.child(root, "body")
        kind = next((SafeXml.local(c.tag) for c in body), "") if body is not None else ""
        if kind == "spreadsheet":
            return self._spreadsheet(body[0], builder)
        if kind == "presentation":
            return self._presentation(body[0], builder)
        if kind == "text":
            self._blocks(body[0], builder)
            return builder.build()
        raise UnreadableDocumentError(f"{path.name}: unbekannter OpenDocument-Inhalt ('{kind}')")

    # ---- kinds ---------------------------------------------------------------------------------------
    def _spreadsheet(self, spreadsheet: ET.Element, builder: ExtractedTextBuilder) -> ExtractedText:
        number, filled = 0, 0
        for table in SafeXml.children(spreadsheet, "table"):
            number += 1
            builder.text(PartMarkers.sheet(number, SafeXml.attr(table, "name", "") or ""))
            self._nested_heads(table, builder)
            if builder.table(self._table_rows(table)):
                filled += 1
            else:
                builder.text("[leeres Blatt]")
        if not filled:
            raise UnreadableDocumentError(f"{builder.name}: enthält keinen lesbaren Text (alle Blätter leer)")
        return builder.build(parts=number)

    def _presentation(self, presentation: ET.Element, builder: ExtractedTextBuilder) -> ExtractedText:
        number, filled = 0, 0
        for page in SafeXml.children(presentation, "page"):
            number += 1
            builder.text(PartMarkers.slide(number))
            before = builder.block_count
            notes = []
            for child in page:
                if SafeXml.local(child.tag) == "notes":
                    inner = ExtractedTextBuilder(builder.name)
                    self._blocks(child, inner)
                    builder.adopt_heads(inner)
                    notes.append("\n\n".join(inner.blocks))
                else:
                    self._blocks_of(child, builder)
            if any(notes):
                builder.text("Notizen:\n" + "\n".join(n for n in notes if n))
            if builder.block_count > before:
                filled += 1
            else:
                builder.text("[kein Text auf dieser Folie]")
        if not filled:
            raise UnreadableDocumentError(f"{builder.name}: enthält keinen lesbaren Text (nur Bilder?)")
        return builder.build(parts=number)

    # ---- text ----------------------------------------------------------------------------------------
    def _blocks(self, parent: ET.Element, builder: ExtractedTextBuilder) -> None:
        for child in parent:
            self._blocks_of(child, builder)

    def _blocks_of(self, element: ET.Element, builder: ExtractedTextBuilder) -> None:
        name = SafeXml.local(element.tag)
        if name in self.SKIPPED:
            return
        if name == "h":
            level = SafeXml.attr(element, "outline-level", "1") or "1"
            text = self._text(element).strip()
            if text:
                builder.text(f"{'#' * min(int(level) if level.isdigit() else 1, 6)} {text}")
        elif name == "p":
            builder.text(self._text(element))
        elif name == "list":
            builder.text("\n".join(self._list_lines(element, 0)))
        elif name == "table":
            self._nested_heads(element, builder)
            builder.table(self._table_rows(element))
        else:
            self._blocks(element, builder)

    def _nested_heads(self, table: ET.Element, builder: ExtractedTextBuilder) -> None:
        """a table inside a cell is flattened into its cell's text; its head still goes to the bank rule"""
        for nested in SafeXml.descendants(table, "table"):
            builder.head(self._table_rows(nested))

    def _list_lines(self, element: ET.Element, depth: int) -> list[str]:
        lines = []
        for item in element:
            if SafeXml.local(item.tag) not in ("list-item", "list-header"):
                continue
            for child in item:
                name = SafeXml.local(child.tag)
                if name in ("p", "h"):
                    text = self._text(child).strip().replace("\n", " ")
                    if text:
                        lines.append("  " * depth + "- " + text)
                elif name == "list":
                    lines += self._list_lines(child, depth + 1)
        return lines

    def _text(self, element: ET.Element) -> str:
        pieces: list[str] = []
        self._inline(element, pieces)
        return re.sub(f"[ \t]*{self.BOUNDARY}[{self.BOUNDARY}\\s]*", "\n", "".join(pieces).strip(self.BOUNDARY))

    def _inline(self, element: ET.Element, out: list[str]) -> None:
        out.append(element.text or "")
        for child in element:
            name = SafeXml.local(child.tag)
            if name == "s":
                count = SafeXml.attr(child, "c", "1") or "1"
                out.append(" " * (int(count) if count.isdigit() else 1))
            elif name == "tab":
                out.append("\t")
            elif name == "line-break":
                out.append("\n")
            elif name in self.NESTED_BLOCKS:
                out.append(self.BOUNDARY)
                self._inline(child, out)
                out.append(self.BOUNDARY)
            elif name == "table-cell":
                self._inline(child, out)
                out.append(" ")
            elif name not in self.SKIPPED:
                self._inline(child, out)
            out.append(child.tail or "")

    # ---- tables --------------------------------------------------------------------------------------
    def _table_rows(self, table: ET.Element) -> list[list[str]]:
        rows: list[list[str]] = []
        for row in self._rows_of(table):
            cells = self._cells(row)
            if not any(cells):
                continue            # repeated or not, an empty row is never materialised
            rows.extend([cells] * self._repeat(row, "number-rows-repeated"))
        return rows

    def _rows_of(self, parent: ET.Element):
        for child in parent:
            name = SafeXml.local(child.tag)
            if name == "table-row":
                yield child
            elif name in ("table-header-rows", "table-rows", "table-row-group"):
                yield from self._rows_of(child)

    def _cells(self, row: ET.Element) -> list[str]:
        cells: list[str] = []
        pending_empty = 0
        for cell in SafeXml.children(row, "table-cell", "covered-table-cell"):
            count = self._repeat(cell, "number-columns-repeated")
            text = self._cell_text(cell) if SafeXml.local(cell.tag) == "table-cell" else ""
            if not text:
                pending_empty += count
                continue
            cells.extend([""] * pending_empty + [text] * count)
            pending_empty = 0
        return cells

    def _repeat(self, element: ET.Element, attribute: str) -> int:
        value = SafeXml.attr(element, attribute, "1") or "1"
        count = int(value) if value.isdigit() else 1
        if count > self.MAX_REPEAT and any(self._cell_text(c) for c in ([element] if SafeXml.local(element.tag) == "table-cell" else SafeXml.children(element, "table-cell"))):
            raise DocumentTooLargeError(f"Tabelle mit {count} wiederholten Zellen oder Zeilen mit Inhalt - zu groß")
        return max(count, 1)

    def _cell_text(self, cell: ET.Element) -> str:
        texts = []
        for child in cell:
            name = SafeXml.local(child.tag)
            if name in ("p", "h"):
                texts.append(self._text(child).strip())
            elif name == "list":
                texts.extend(line.strip("- ").strip() for line in self._list_lines(child, 0))
            elif name == "table":
                texts.extend(c for row in self._table_rows(child) for c in row)
        text = "\n".join(t for t in texts if t)
        if text:
            return text
        for attribute in self.VALUE_ATTRIBUTES:
            value = SafeXml.attr(cell, attribute)
            if value:
                return value
        return ""
