"""Test support: writes the 'Workbook' stream of a BIFF8 workbook (invented content only).

XlsWorkbookBuilder(max_record) - max_record is the largest record data; a small value forces the
shared string table into many CONTINUE records, where a string's characters are split and the
continuation states its compression anew (one byte per character when the piece is all Latin-1).
XF 0 = General, XF 1 = built-in date format 14, XF 2 = custom 'DD.MM.YYYY HH:MM' (id 164).
Cells per sheet: add_sheet(name, hidden) -> list to append records to via the cell methods."""
from __future__ import annotations

import struct


class XlsWorkbookBuilder:
    GENERAL, DATE, CUSTOM_DATE = 0, 1, 2

    def __init__(self, max_record: int = 8224, password: bool = False, date_1904: bool = False):
        self.max_record = max_record
        self.password = password
        self.date_1904 = date_1904
        self.strings: list[tuple[str, int, int]] = []
        self.sheets: list[tuple[str, int, int, list[bytes]]] = []

    @staticmethod
    def record(kind: int, data: bytes) -> bytes:
        return struct.pack("<HH", kind, len(data)) + data

    @staticmethod
    def unicode(text: str, length_format: str = "<H") -> bytes:
        try:
            return struct.pack(length_format, len(text)) + b"\x00" + text.encode("latin-1")
        except UnicodeEncodeError:
            return struct.pack(length_format, len(text)) + b"\x01" + text.encode("utf-16-le")

    def add_sheet(self, name: str, hidden: bool = False, kind: int = 0) -> list[bytes]:
        cells: list[bytes] = []
        self.sheets.append((name, int(hidden), kind, cells))
        return cells

    def sst(self, text: str, runs: int = 0, phonetic: int = 0) -> int:
        self.strings.append((text, runs, phonetic))
        return len(self.strings) - 1

    # ---- cells

    def label_sst(self, row: int, col: int, text: str, runs: int = 0, phonetic: int = 0) -> bytes:
        return self.record(0x00FD, struct.pack("<HHHI", row, col, 0, self.sst(text, runs, phonetic)))

    def rk(self, row: int, col: int, rk: int, xf: int = 0) -> bytes:
        return self.record(0x027E, struct.pack("<HHHI", row, col, xf, rk))

    def mulrk(self, row: int, first: int, values: list[tuple[int, int]]) -> bytes:
        body = b"".join(struct.pack("<HI", xf, rk) for xf, rk in values)
        return self.record(0x00BD, struct.pack("<HH", row, first) + body
                           + struct.pack("<H", first + len(values) - 1))

    def number(self, row: int, col: int, value: float, xf: int = 0) -> bytes:
        return self.record(0x0203, struct.pack("<HHHd", row, col, xf, value))

    def formula_text(self, row: int, col: int, text: str) -> list[bytes]:
        result = b"\x00\x00\x00\x00\x00\x00\xff\xff"
        return [self.record(0x0006, struct.pack("<HHH", row, col, 0) + result + bytes(8)),
                self.record(0x0207, self.unicode(text))]

    def boolean(self, row: int, col: int, value: bool) -> bytes:
        return self.record(0x0205, struct.pack("<HHHBB", row, col, 0, int(value), 0))

    # ---- stream

    def build(self) -> bytes:
        bof_globals = self.record(0x0809, struct.pack("<HHHHII", 0x0600, 0x0005, 0, 0, 0, 0))
        head = bof_globals
        if self.password:
            head += self.record(0x002F, bytes(6))
        head += self.record(0x0022, struct.pack("<H", int(self.date_1904)))
        head += self.record(0x041E, struct.pack("<H", 164) + self.unicode("DD.MM.YYYY HH:MM"))
        for format_id in (0, 14, 164):
            head += self.record(0x00E0, struct.pack("<HH", 0, format_id) + bytes(16))
        tail = self._sst() + self.record(0x000A, b"")
        offset = len(head) + len(tail) + sum(4 + 6 + len(self.unicode(name, "<B")) for name, *_ in self.sheets)
        bound, bodies = b"", b""
        for name, hidden, kind, cells in self.sheets:
            bound += self.record(0x0085, struct.pack("<IBB", offset + len(bodies), hidden, kind)
                                 + self.unicode(name, "<B"))
            bodies += self.record(0x0809, struct.pack("<HHHHII", 0x0600, 0x0010, 0, 0, 0, 0)) \
                + b"".join(cells) + self.record(0x000A, b"")
        return head + bound + tail + bodies

    def _sst(self) -> bytes:
        if not self.strings:
            return b""
        segments = [bytearray(struct.pack("<II", len(self.strings), len(self.strings)))]

        def room() -> int:
            return self.max_record - len(segments[-1])

        def put(data: bytes) -> None:
            for byte in data:
                if room() <= 0:
                    segments.append(bytearray())
                segments[-1].append(byte)

        for text, runs, phonetic in self.strings:
            flags = (0x08 if runs else 0) | (0x04 if phonetic else 0)
            put(struct.pack("<H", len(text)))
            if room() <= 0:
                segments.append(bytearray())
            flag_at = (len(segments) - 1, len(segments[-1]))
            put(bytes([flags]))
            put((struct.pack("<H", runs) if runs else b"") + (struct.pack("<i", phonetic) if phonetic else b""))
            position, first = 0, True
            while position < len(text):
                count = min(len(text) - position, room())
                wide = any(ord(char) > 255 for char in text[position:position + count])
                if wide:
                    count = min(len(text) - position, room() // 2)
                if count == 0:
                    segments.append(bytearray(b"\x00"))
                    flag_at, first = (len(segments) - 1, 0), False
                    continue
                piece = text[position:position + count]
                segment, at = flag_at
                segments[segment][at] = (flags if first else 0) | int(wide)
                segments[-1].extend(piece.encode("utf-16-le" if wide else "latin-1"))
                position += count
                first = False
            put(bytes(4 * runs) + bytes(phonetic))
        records = self.record(0x00FC, bytes(segments[0]))
        return records + b"".join(self.record(0x003C, bytes(segment)) for segment in segments[1:])
