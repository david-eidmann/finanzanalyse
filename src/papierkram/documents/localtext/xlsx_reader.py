"""Excel workbooks (xlsx, xlsm): every worksheet, in workbook order, as one Markdown table.

Rules: per sheet the marker PartMarkers.sheet(n, name) ('(ausgeblendet)' behind the name of a hidden
sheet), then the used range - cells are placed by their reference (A1, C1: the empty B stays empty, so
columns stay aligned), empty rows dropped, the first non-empty row is the header. Values: shared and
inline strings (with Excel's escapes _xHHHH_ decoded as Excel does: '_x000D_' is a carriage return,
'_x005F_' an underscore, so '_x005F_x000D_' stays the literal text; control characters other than tab
and line ends are dropped), booleans (WAHR/FALSCH), error texts, numbers as stored with a decimal
point, dates ISO (XlsxCellFormats); a formula gives its cached value (what Excel last calculated). An empty sheet
is '[leeres Blatt]'; chart sheets and other parts without cells are named in a note; a workbook without
a single value is unreadable. parts = number of worksheets; table_heads = the first rows of each."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from ..transcription.errors import UnreadableDocumentError
from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .local_text_reader import LocalTextReader
from .opc_relationships import OpcRelationships
from .part_markers import PartMarkers
from .safe_xml import SafeXml
from .xlsx_cell_formats import XlsxCellFormats
from .zip_parts import ZipParts


class XlsxReader(LocalTextReader):
    WORKBOOK = "xl/workbook.xml"
    REFERENCE = re.compile(r"([A-Za-z]{1,3})(\d+)")
    MAX_COLUMNS = 16384
    MAX_ROW = 1_048_576
    NOT_TEXT = {"rPh", "phoneticPr", "rPr"}
    NO_FORMULA_VALUE = "[Formel ohne gespeicherten Wert]"
    ESCAPE = re.compile(r"_x([0-9A-Fa-f]{4})_")
    CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

    def read(self, path: Path) -> ExtractedText:
        builder = ExtractedTextBuilder(path.name)
        with ZipParts(path) as parts:
            if not parts.has(self.WORKBOOK):
                raise UnreadableDocumentError(f"{path.name}: keine Excel-Arbeitsmappe ({self.WORKBOOK} fehlt)")
            workbook = parts.xml(self.WORKBOOK)
            relations = OpcRelationships.of(parts, self.WORKBOOK)
            properties = SafeXml.child(workbook, "workbookPr")
            date1904 = properties is not None and (SafeXml.attr(properties, "date1904", "") or "").lower() in ("1", "true")
            styles = parts.xml("xl/styles.xml") if parts.has("xl/styles.xml") else None
            formats = XlsxCellFormats(styles, date1904)
            strings = self._shared_strings(parts)
            sheets = SafeXml.child(workbook, "sheets")
            number, filled, no_formula_value = 0, 0, 0
            for sheet in (SafeXml.children(sheets, "sheet") if sheets is not None else ()):
                name = SafeXml.attr(sheet, "name", "") or ""
                kind, part = relations.get(SafeXml.relation_id(sheet), ("", ""))
                if kind != "worksheet":
                    builder.note(f"Das Blatt '{name}' ist kein Tabellenblatt ({kind or 'unbekannt'}) und enthält keinen Text.")
                    continue
                if not parts.has(part):
                    raise UnreadableDocumentError(f"{path.name}: Tabellenblatt '{name}' fehlt im Container ({part})")
                number += 1
                if SafeXml.attr(sheet, "state", "visible") in ("hidden", "veryHidden"):
                    name += " (ausgeblendet)"
                builder.text(PartMarkers.sheet(number, name))
                rows = self._rows(parts.xml(part), strings, formats, path.name)
                no_formula_value += sum(1 for row in rows for cell in row if cell == self.NO_FORMULA_VALUE)
                if not builder.table(rows):
                    builder.text("[leeres Blatt]")
                else:
                    filled += 1
        if not filled:
            raise UnreadableDocumentError(f"{path.name}: enthält keinen lesbaren Text (alle Blätter leer)")
        if no_formula_value:
            builder.note(f"{no_formula_value} Formelzelle(n) ohne gespeicherten Wert - im Original nachsehen.")
        if formats.numbers_without_styles:
            builder.note("Die Datei hat keine Formatvorlagen (styles.xml): Datumszellen stehen als Zahl (Seriennummer).")
        return builder.build(parts=number)

    def _shared_strings(self, parts: ZipParts) -> list[str]:
        if not parts.has("xl/sharedStrings.xml"):
            return []
        return [self._rich_text(si) for si in SafeXml.children(parts.xml("xl/sharedStrings.xml"), "si")]

    def _rich_text(self, element: ET.Element) -> str:
        pieces = []
        for child in element:
            name = SafeXml.local(child.tag)
            if name == "t":
                pieces.append(child.text or "")
            elif name == "r":
                pieces.extend(t.text or "" for t in SafeXml.children(child, "t"))
        return self._unescape("".join(pieces))

    @classmethod
    def _unescape(cls, text: str) -> str:
        """ST_Xstring: '_xHHHH_' is the UTF-16 code unit HHHH (a pair of them one character)"""
        if "_x" not in text:
            return text
        decoded = cls.ESCAPE.sub(lambda match: chr(int(match.group(1), 16)), text)
        decoded = decoded.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
        return cls.CONTROL.sub("", decoded)

    def _rows(self, sheet: ET.Element, strings: list[str], formats: XlsxCellFormats, name: str) -> list[list[str]]:
        data = SafeXml.child(sheet, "sheetData")
        cells: dict[int, dict[int, str]] = {}
        row_number = 0
        for row in (SafeXml.children(data, "row") if data is not None else ()):
            declared = SafeXml.attr(row, "r", "")
            row_number = int(declared) if declared and declared.isdigit() else row_number + 1
            column = -1
            for cell in SafeXml.children(row, "c"):
                reference = SafeXml.attr(cell, "r", "")
                column = self._column(reference, name) if reference else column + 1
                value = self._value(cell, strings, formats, name)
                if value.strip():
                    cells.setdefault(row_number, {})[column] = value
        if not cells:
            return []
        first = min(c for row in cells.values() for c in row)
        last = max(c for row in cells.values() for c in row)
        return [[cells[r].get(c, "") for c in range(first, last + 1)] for r in sorted(cells)]

    def _column(self, reference: str, name: str) -> int:
        match = self.REFERENCE.fullmatch(reference)
        if not match:
            raise UnreadableDocumentError(f"{name}: ungültige Zellbezeichnung '{reference}'")
        index = 0
        for letter in match.group(1).upper():
            index = index * 26 + ord(letter) - 64
        if index > self.MAX_COLUMNS or int(match.group(2)) > self.MAX_ROW:
            raise UnreadableDocumentError(f"{name}: Zelle '{reference}' außerhalb des Tabellenbereichs")
        return index - 1

    def _value(self, cell: ET.Element, strings: list[str], formats: XlsxCellFormats, name: str) -> str:
        kind = SafeXml.attr(cell, "t", "n")
        if kind == "inlineStr":
            inline = SafeXml.child(cell, "is")
            return self._rich_text(inline) if inline is not None else ""
        v = SafeXml.child(cell, "v")
        if v is None and SafeXml.child(cell, "f") is not None:
            return self.NO_FORMULA_VALUE
        text = (v.text or "") if v is not None else ""
        if kind == "s":
            try:
                return strings[int(text)]
            except (ValueError, IndexError):
                raise UnreadableDocumentError(f"{name}: ungültiger Verweis '{text}' auf die Textliste") from None
        if kind == "b":
            return "WAHR" if text.strip().lower() in ("1", "true") else "FALSCH"
        if kind == "str":
            return self._unescape(text)
        if kind in ("e", "d"):
            return text
        style = SafeXml.attr(cell, "s", "0") or "0"
        return formats.number(text, int(style) if style.isdigit() else 0) if text.strip() else ""
