"""The piece table of a Word 97-2003 document (CLX -> Pcdt -> PlcPcd, MS-DOC 2.9.38): which character
positions (CP) are stored where in the WordDocument stream, one byte per character (cp1252) or two
(UTF-16LE). text(start, end) gives the characters of a CP range in document order. Every offset is
checked; a piece table that does not add up raises UnreadableDocumentError."""
from __future__ import annotations

import struct

from .ole_refusal import OleRefusal


class DocPieceTable:
    PRC, PCDT = 0x01, 0x02

    def __init__(self, clx: bytes, document: bytes, refusal: OleRefusal):
        self._document = document
        self._refusal = refusal
        self._pieces = self._parse(clx)

    @property
    def end(self) -> int:
        return self._pieces[-1][1] if self._pieces else 0

    def text(self, start: int, end: int) -> str:
        if end > self.end:
            raise self._broken(f"Text bis Zeichen {end}, Stücktabelle reicht bis {self.end}")
        parts = []
        for piece_start, piece_end, offset, compressed in self._pieces:
            low, high = max(start, piece_start), min(end, piece_end)
            if low >= high:
                continue
            if compressed:
                first = offset + low - piece_start
                parts.append(self._cp1252(self._document[first:first + high - low]))
            else:
                first = offset + 2 * (low - piece_start)
                parts.append(self._document[first:first + 2 * (high - low)].decode("utf-16-le", "surrogatepass"))
        joined = "".join(parts)
        return joined.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")

    def _parse(self, clx: bytes) -> list[tuple[int, int, int, bool]]:
        position = 0
        try:
            while clx[position] == self.PRC:
                length = struct.unpack_from("<h", clx, position + 1)[0]
                if length < 0:
                    raise self._broken("Formatliste der Stücktabelle ungültig")
                position += 3 + length
            if clx[position] != self.PCDT:
                raise self._broken("keine Stücktabelle")
            size = struct.unpack_from("<I", clx, position + 1)[0]
            table = clx[position + 5:position + 5 + size]
        except (IndexError, struct.error) as error:
            raise self._broken("Stücktabelle abgeschnitten") from error
        if len(table) != size or size < 16 or (size - 4) % 12:
            raise self._broken("Stücktabelle hat eine falsche Länge")
        count = (size - 4) // 12
        cps = struct.unpack_from(f"<{count + 1}I", table)
        if cps[0] != 0 or any(b <= a for a, b in zip(cps, cps[1:])):
            raise self._broken("Zeichenpositionen der Stücktabelle ungeordnet")
        pieces = []
        for index in range(count):
            raw_fc = struct.unpack_from("<I", table, 4 * (count + 1) + 8 * index + 2)[0]
            compressed = bool(raw_fc & 0x40000000)
            fc = raw_fc & 0x3FFFFFFF
            offset = fc // 2 if compressed else fc
            length = (cps[index + 1] - cps[index]) * (1 if compressed else 2)
            if offset + length > len(self._document):
                raise self._broken(f"Textstück {index} liegt hinter dem Ende des Dokuments")
            pieces.append((cps[index], cps[index + 1], offset, compressed))
        return pieces

    @staticmethod
    def _cp1252(raw: bytes) -> str:
        try:
            return raw.decode("cp1252")
        except UnicodeDecodeError:
            return "".join(bytes([byte]).decode("cp1252", "strict") if byte not in (0x81, 0x8D, 0x8F, 0x90, 0x9D)
                           else chr(byte) for byte in raw)

    def _broken(self, what: str):
        return self._refusal.unreadable(f"Datei beschädigt ({what})")
