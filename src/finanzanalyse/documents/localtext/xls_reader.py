"""Old Excel workbooks (.xls, Excel 97-2003 = BIFF8 in an OLE2 container), read like the xlsx reader:
per worksheet the marker PartMarkers.sheet(n, name) ('(ausgeblendet)' behind a hidden sheet), then the
used range as one Markdown table (cells placed by row and column), '[leeres Blatt]' for an empty one;
chart and macro sheets are named in a note. Values as XlsCellText writes them. parts = worksheets.

Fail closed: Excel 5/95 and older (a 'Book' stream, BIFF5) and every record the reader cannot decode
for sure -> UnreadableDocumentError with the way in (save as .xlsx); FILEPASS ->
PasswordProtectedDocumentError; a workbook without any value -> UnreadableDocumentError."""
from __future__ import annotations

import struct
from pathlib import Path

from .biff_records import BiffRecords
from .biff_string_reader import BiffStringReader
from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .local_text_reader import LocalTextReader
from .ole_compound_file import OleCompoundFile
from .ole_refusal import OleRefusal
from .part_markers import PartMarkers
from .xls_cell_text import XlsCellText
from .xls_shared_strings import XlsSharedStrings
from .xls_sheet_cells import XlsSheetCells


class XlsReader(LocalTextReader):
    HINT = "in Excel als .xlsx speichern und neu einwerfen"
    BOF, FILEPASS, BOUNDSHEET, SST = 0x0809, 0x002F, 0x0085, 0x00FC
    DATEMODE, FORMAT, XF = 0x0022, 0x041E, 0x00E0
    BIFF8, GLOBALS, WORKSHEET = 0x0600, 0x0005, 0x0010
    SHEET_KINDS = {1: "ein Makroblatt", 2: "ein Diagramm", 6: "ein VBA-Modul"}

    def read(self, path: Path) -> ExtractedText:
        refusal = OleRefusal(path.name, self.HINT)
        ole = OleCompoundFile(path.read_bytes(), refusal)
        if not ole.has("Workbook"):
            if ole.has("Book"):
                raise refusal.unreadable("Excel-Format älter als Excel 97 (BIFF5) wird nicht gelesen")
            raise refusal.unreadable("keine Excel-Arbeitsmappe (Teil 'Workbook' fehlt)")
        records = BiffRecords(ole.read("Workbook"), refusal)
        sheets, strings, date_xfs, date_1904 = self._globals(records, refusal)
        cells_reader = XlsSheetCells(strings, date_xfs, XlsCellText(date_1904), refusal)
        builder = ExtractedTextBuilder(path.name)
        number = filled = 0
        for offset, hidden, kind, name in sheets:
            if kind != 0:
                builder.note(f"Das Blatt '{name}' ist {self.SHEET_KINDS.get(kind, 'kein Tabellenblatt')} "
                             f"und wurde nicht abgeschrieben.")
                continue
            substream = records.substream(offset)
            self._check_bof(next(substream), self.WORKSHEET, refusal, f"Blatt '{name}'")
            cells = cells_reader.read(substream, name)
            number += 1
            builder.text(PartMarkers.sheet(number, name + (" (ausgeblendet)" if hidden else "")))
            if builder.table(self._rows(cells)):
                filled += 1
            else:
                builder.text("[leeres Blatt]")
        if not filled:
            raise refusal.unreadable("enthält keinen lesbaren Wert (alle Blätter leer)")
        return builder.build(parts=number)

    def _globals(self, records: BiffRecords, refusal: OleRefusal):
        stream = records.substream(0)
        self._check_bof(next(stream), self.GLOBALS, refusal, "Arbeitsmappe")
        sheets, strings, formats, xf_formats, date_1904 = [], (), {}, [], False
        try:
            for record in stream:
                data = record.data
                if record.kind == self.FILEPASS:
                    raise refusal.password()
                if record.kind == self.BOUNDSHEET:
                    offset, hidden, kind = struct.unpack_from("<IBB", data)
                    name = BiffStringReader((data[6:],), refusal, "Blattname").unicode_string(length_bytes=1)
                    sheets.append((offset, bool(hidden & 0x03), kind, name))
                elif record.kind == self.SST:
                    strings = XlsSharedStrings.parse(record, refusal)
                elif record.kind == self.DATEMODE:
                    date_1904 = struct.unpack_from("<H", data)[0] == 1
                elif record.kind == self.FORMAT:
                    format_id = struct.unpack_from("<H", data)[0]
                    formats[format_id] = BiffStringReader((data[2:],), refusal, "Zahlenformat").unicode_string()
                elif record.kind == self.XF:
                    xf_formats.append(struct.unpack_from("<H", data, 2)[0])
        except struct.error as error:
            raise refusal.unreadable(f"Datei beschädigt (Arbeitsmappe: {error})") from error
        date_xfs = frozenset(index for index, format_id in enumerate(xf_formats)
                             if XlsCellText.is_date_format(format_id, formats.get(format_id)))
        return sheets, strings, date_xfs, date_1904

    def _check_bof(self, record, expected: int, refusal: OleRefusal, what: str) -> None:
        if record.kind != self.BOF or len(record.data) < 4:
            raise refusal.unreadable(f"Datei beschädigt ({what} beginnt nicht mit BOF)")
        version, kind = struct.unpack_from("<HH", record.data)
        if version != self.BIFF8:
            raise refusal.unreadable(f"Excel-Format älter als Excel 97 (Version {version:#06x}) wird nicht gelesen")
        if kind != expected:
            raise refusal.unreadable(f"Datei beschädigt ({what}: Art {kind:#06x} statt {expected:#06x})")

    @staticmethod
    def _rows(cells: dict[tuple[int, int], str]) -> list[list[str]]:
        if not cells:
            return []
        first = min(column for _, column in cells)
        last = max(column for _, column in cells)
        rows = sorted({row for row, _ in cells})
        return [[cells.get((row, column), "") for column in range(first, last + 1)] for row in rows]
