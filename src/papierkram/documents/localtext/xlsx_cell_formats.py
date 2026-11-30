"""The cell formats of an xlsx (xl/styles.xml: numFmts + cellXfs): which style index is a date or an
elapsed time, and the text of a number cell by its style. The rules of dates and numbers are
SpreadsheetValues'. Without styles.xml every number is written plain and `numbers_without_styles`
counts them (a date would then show as its serial - the reader says so in a note)."""
from __future__ import annotations

from xml.etree import ElementTree as ET

from .safe_xml import SafeXml
from .spreadsheet_values import SpreadsheetValues


class XlsxCellFormats:
    def __init__(self, styles: ET.Element | None, date1904: bool):
        self.values = SpreadsheetValues(date1904)
        self.has_styles = styles is not None
        self.numbers_without_styles = 0
        self.date_styles: set[int] = set()
        self.duration_styles: dict[int, str] = {}
        if styles is not None:
            self._read(styles)

    def number(self, text: str, style: int) -> str:
        if not self.has_styles:
            self.numbers_without_styles += 1
        return self.values.text(text, style in self.date_styles, self.duration_styles.get(style, ""))

    def _read(self, styles: ET.Element) -> None:
        codes = {}
        numfmts = SafeXml.child(styles, "numFmts")
        for fmt in (SafeXml.children(numfmts, "numFmt") if numfmts is not None else ()):
            codes[SafeXml.attr(fmt, "numFmtId", "")] = SafeXml.attr(fmt, "formatCode", "") or ""
        xfs = SafeXml.child(styles, "cellXfs")
        for index, xf in enumerate(SafeXml.children(xfs, "xf") if xfs is not None else ()):
            fmt_id = SafeXml.attr(xf, "numFmtId", "0") or "0"
            code = codes.get(fmt_id, "")
            if fmt_id.isdigit() and SpreadsheetValues.is_date_id(int(fmt_id)) or SpreadsheetValues.is_date_code(code):
                self.date_styles.add(index)
            elif SpreadsheetValues.duration_kind(code):
                self.duration_styles[index] = SpreadsheetValues.duration_kind(code)
