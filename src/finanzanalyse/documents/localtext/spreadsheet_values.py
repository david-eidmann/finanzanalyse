"""One place for what a spreadsheet value looks like in a transcript (xlsx and xls readers both use it).

Date formats: the built-in number format ids 14-22, 27-36, 45-47, 50-58, or a format code that has d, m,
y, h or s outside of quoted text, [..] brackets (colours, conditions, locales), escaped characters and
the words General/Standard; General, Standard, '@' and an empty code are never dates (a number must
never be shown as a date). A date cell is written ISO (YYYY-MM-DD, with ' HH:MM' when the serial has a
time part; a serial below 1 is a pure time 'HH:MM'), in the 1900 system (with its fake 29 Feb 1900:
serial 60 stays a number) or the 1904 system. Other numbers are written as stored: integers without
'.0', others with 12 significant digits, decimal point, no thousands separator."""
from __future__ import annotations

import math
import re
from datetime import date, timedelta


class SpreadsheetValues:
    BUILT_IN_DATES = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))
    MAX_SERIAL = 2_958_465           # 31 Dec 9999
    INTEGER = re.compile(r"-?\d+")

    def __init__(self, date1904: bool):
        self.date1904 = date1904

    def text(self, text: str, is_date: bool, duration: str = "") -> str:
        """duration: '' (no), 'hm' (hours:minutes) or 'hms' (hours:minutes:seconds) for an elapsed-time format"""
        text = text.strip()
        if self.INTEGER.fullmatch(text) and not is_date and not duration:
            return str(int(text))
        try:
            value = float(text)
        except ValueError:
            return text
        if not math.isfinite(value):
            return text
        if is_date:
            written = self._date(value)
            if written:
                return written
        if duration and 0 <= value < 1e6:
            seconds = round(value * 86400)
            clock = f"{seconds // 3600}:{seconds % 3600 // 60:02d}"
            return clock + (f":{seconds % 60:02d}" if duration == "hms" else "")
        return str(int(value)) if value == int(value) and abs(value) < 1e15 else format(value, ".15g")

    @classmethod
    def duration_kind(cls, code: str) -> str:
        """'' when the code is no elapsed-time format, else 'hms' when it shows seconds, else 'hm'"""
        if not cls.is_duration_code(code):
            return ""
        shown = re.sub(r'"[^"]*"|\\.|\[\$[^\]]*\]', "", code)
        return "hms" if re.search(r"s", shown, re.IGNORECASE) else "hm"

    def _date(self, serial: float) -> str:
        if serial < 0 or serial > self.MAX_SERIAL:
            return ""
        days = int(serial // 1)
        minutes = round((serial - days) * 1440)
        if days == 0:
            return f"{minutes // 60 % 24:02d}:{minutes % 60:02d}"
        if not self.date1904 and days == 60:
            return ""
        base = date(1904, 1, 1) if self.date1904 else (date(1899, 12, 31) if days < 60 else date(1899, 12, 30))
        try:
            day = base + timedelta(days=days + (minutes >= 1440))
        except OverflowError:
            return ""
        minutes %= 1440
        iso = day.isoformat()
        return f"{iso} {minutes // 60:02d}:{minutes % 60:02d}" if minutes else iso

    @classmethod
    def is_date_id(cls, format_id: int) -> bool:
        return format_id in cls.BUILT_IN_DATES

    @classmethod
    def is_duration_code(cls, code: str) -> bool:
        """an elapsed-time format ([h]:mm, [mm]:ss, [s]): a length of time, not a point in time"""
        code = re.sub(r'"[^"]*"|\\.', "", code)
        return re.search(r"\[(h+|m+|s+)\]", code, re.IGNORECASE) is not None

    @classmethod
    def is_date_code(cls, code: str) -> bool:
        if cls.is_duration_code(code):
            return False
        code = re.sub(r"\[(h+|m+|s+)\]", r"\1", code, flags=re.IGNORECASE)
        code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.|_.|\*.', "", code)
        code = re.sub(r"general|standard", "", code, flags=re.IGNORECASE)
        return re.search(r"[dmyhs]", code, re.IGNORECASE) is not None
