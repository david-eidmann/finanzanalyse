"""The text of one value of an old Excel workbook, written exactly as the xlsx reader writes it (one
place for the rules: SpreadsheetValues - raw stored value, integers without '.0', 12 significant digits,
dates ISO in the 1900 or 1904 system, booleans WAHR/FALSCH). Which XF index is a date is decided by
the caller with is_date_format (SpreadsheetValues). A value that is no finite number
raises ValueError (the reader refuses the file)."""
from __future__ import annotations

import math

from .spreadsheet_values import SpreadsheetValues


class XlsCellText:
    TRUE = "WAHR"
    FALSE = "FALSCH"

    def __init__(self, date_1904: bool):
        self._values = SpreadsheetValues(date_1904)

    @staticmethod
    def is_date_format(format_id: int, format_string: str | None) -> bool:
        if format_string is not None:
            return SpreadsheetValues.is_date_code(format_string)
        return SpreadsheetValues.is_date_id(format_id)

    def number(self, value: float, is_date: bool = False) -> str:
        if not math.isfinite(value):
            raise ValueError(f"Zahl {value}")
        return self._values.text(repr(value), is_date)

    @classmethod
    def boolean(cls, value: bool) -> str:
        return cls.TRUE if value else cls.FALSE
