"""The cell values of one worksheet substream of a BIFF8 workbook: (row, column) -> cell text.

Read: LABELSST, LABEL, RSTRING, RK, MULRK, NUMBER, FORMULA (its cached result: number, boolean,
error, or the text of the STRING record that follows), BOOLERR. BLANK/MULBLANK and everything else
(formats, drawings, notes) is ignored. A cell the reader cannot decode for sure raises."""
from __future__ import annotations

import struct

from .biff_record import BiffRecord
from .biff_string_reader import BiffStringReader
from .ole_refusal import OleRefusal
from .xls_cell_text import XlsCellText


class XlsSheetCells:
    LABELSST, LABEL, RSTRING = 0x00FD, 0x0204, 0x00D6
    RK, MULRK, NUMBER = 0x027E, 0x00BD, 0x0203
    FORMULA, STRING, BOOLERR = 0x0006, 0x0207, 0x0205
    ERRORS = {0x00: "#NULL!", 0x07: "#DIV/0!", 0x0F: "#VALUE!", 0x17: "#REF!", 0x1D: "#NAME?",
              0x24: "#NUM!", 0x2A: "#N/A", 0x2B: "#GETTING_DATA"}
    MAX_COLUMNS = 256  # BIFF8: columns A..IV

    def __init__(self, strings: tuple[str, ...], date_xfs: frozenset[int], cell_text: XlsCellText,
                 refusal: OleRefusal):
        self._strings = strings
        self._date_xfs = date_xfs
        self._text = cell_text
        self._refusal = refusal

    def read(self, records, sheet: str) -> dict[tuple[int, int], str]:
        cells: dict[tuple[int, int], str] = {}
        pending_string: tuple[int, int] | None = None
        for record in records:
            try:
                if record.kind == self.STRING:
                    if pending_string is None:
                        raise ValueError("Formeltext ohne Formel")
                    cells[pending_string] = BiffStringReader(
                        record.segments, self._refusal, f"Blatt {sheet}").unicode_string()
                    pending_string = None
                    continue
                if record.kind == self.FORMULA:
                    pending_string = self._formula(record, cells)
                    continue
                self._cell(record, cells)
            except (struct.error, ValueError, IndexError) as error:
                raise self._refusal.unreadable(
                    f"Datei beschädigt (Blatt '{sheet}', Datensatz {record.kind:#06x} an Stelle "
                    f"{record.offset}: {error})") from error
        if pending_string is not None:
            raise self._refusal.unreadable(f"Datei beschädigt (Blatt '{sheet}': Formeltext fehlt)")
        if any(col >= self.MAX_COLUMNS for _, col in cells):
            raise self._refusal.unreadable(
                f"Datei beschädigt (Blatt '{sheet}': Spalte jenseits von {self.MAX_COLUMNS})")
        return {key: value.strip() for key, value in cells.items() if value.strip()}

    def _cell(self, record: BiffRecord, cells: dict[tuple[int, int], str]) -> None:
        data = record.data
        if record.kind == self.LABELSST:
            row, col, _, index = struct.unpack_from("<HHHI", data)
            if index >= len(self._strings):
                raise ValueError(f"Text {index} nicht in der Tabelle der Texte")
            cells[row, col] = self._strings[index]
        elif record.kind in (self.LABEL, self.RSTRING):
            row, col = struct.unpack_from("<HH", data)
            reader = BiffStringReader((data[6:],) + record.continues, self._refusal, "Zelltext")
            cells[row, col] = reader.unicode_string()
        elif record.kind == self.RK:
            row, col, xf, rk = struct.unpack_from("<HHHI", data)
            cells[row, col] = self._number(self._rk(rk), xf)
        elif record.kind == self.MULRK:
            row, first = struct.unpack_from("<HH", data)
            last = struct.unpack_from("<H", data, len(data) - 2)[0]
            count = (len(data) - 6) // 6
            if (len(data) - 6) % 6 or last - first + 1 != count:
                raise ValueError("MULRK-Länge passt nicht")
            for index in range(count):
                xf, rk = struct.unpack_from("<HI", data, 4 + 6 * index)
                cells[row, first + index] = self._number(self._rk(rk), xf)
        elif record.kind == self.NUMBER:
            row, col, xf, value = struct.unpack_from("<HHHd", data)
            cells[row, col] = self._number(value, xf)
        elif record.kind == self.BOOLERR:
            row, col, _, value, is_error = struct.unpack_from("<HHHBB", data)
            cells[row, col] = self._error(value) if is_error else self._boolean(value)

    def _formula(self, record: BiffRecord, cells: dict[tuple[int, int], str]) -> tuple[int, int] | None:
        row, col, xf = struct.unpack_from("<HHH", record.data)
        result = record.data[6:14]
        if len(result) != 8:
            raise ValueError("Formel zu kurz")
        if result[6:8] != b"\xff\xff":
            cells[row, col] = self._number(struct.unpack("<d", result)[0], xf)
            return None
        kind = result[0]
        if kind == 0:
            return row, col
        if kind == 1:
            cells[row, col] = self._boolean(result[2])
        elif kind == 2:
            cells[row, col] = self._error(result[2])
        elif kind != 3:
            raise ValueError(f"Formelergebnis der Art {kind}")
        return None

    def _number(self, value: float, xf: int) -> str:
        return self._text.number(value, xf in self._date_xfs)

    def _boolean(self, value: int) -> str:
        if value not in (0, 1):
            raise ValueError(f"Wahrheitswert {value}")
        return XlsCellText.boolean(bool(value))

    def _error(self, code: int) -> str:
        if code not in self.ERRORS:
            raise ValueError(f"Fehlerwert {code:#x}")
        return self.ERRORS[code]

    @staticmethod
    def _rk(rk: int) -> float:
        if rk & 0x02:
            value = float(rk >> 2 if not rk & 0x80000000 else (rk >> 2) - (1 << 30))
        else:
            value = struct.unpack("<d", struct.pack("<Q", (rk & 0xFFFFFFFC) << 32))[0]
        return value / 100 if rk & 0x01 else value
