"""Reads the data of a BIFF8 record that may go on in CONTINUE records (BiffRecord.segments).

Numbers and skipped bytes simply run on into the next segment. Characters do not: when the characters
of a string reach the end of a segment, the next segment starts with one byte that states anew whether
the rest is stored with one byte per character (Latin-1) or two (UTF-16LE) - the trap of the shared
string table (MS-XLS 2.5.293 XLUnicodeRichExtendedString). Reading past the end of the last segment
raises UnreadableDocumentError."""
from __future__ import annotations

import struct

from .ole_refusal import OleRefusal


class BiffStringReader:
    HIGH_BYTE = 0x01
    EXTENDED = 0x04
    RICH = 0x08

    def __init__(self, segments: tuple[bytes, ...], refusal: OleRefusal, what: str):
        self._segments = segments
        self._refusal = refusal
        self._what = what
        self._index = 0
        self._position = 0

    @property
    def at_end(self) -> bool:
        return self._index == len(self._segments) - 1 and self._position >= len(self._segments[-1])

    def u8(self) -> int:
        return self.take(1)[0]

    def u16(self) -> int:
        return struct.unpack("<H", self.take(2))[0]

    def u32(self) -> int:
        return struct.unpack("<I", self.take(4))[0]

    def take(self, count: int) -> bytes:
        if count < 0:
            raise self._past_end()
        parts = []
        while count:
            available = self._next_bytes()
            piece = available[:count]
            parts.append(piece)
            self._position += len(piece)
            count -= len(piece)
        return b"".join(parts)

    def unicode_string(self, length_bytes: int = 2) -> str:
        """XLUnicodeString (length u16) or ShortXLUnicodeString (length u8), without rich text"""
        count = self.u8() if length_bytes == 1 else self.u16()
        return self.characters(count, self.u8())

    def rich_string(self) -> str:
        """XLUnicodeRichExtendedString: the text; formatting runs and phonetic data are skipped"""
        count, flags = self.u16(), self.u8()
        runs = self.u16() if flags & self.RICH else 0
        phonetic = struct.unpack("<i", self.take(4))[0] if flags & self.EXTENDED else 0
        if phonetic < 0:
            raise self._past_end()
        text = self.characters(count, flags)
        self.take(4 * runs + phonetic)
        return text

    def characters(self, count: int, flags: int) -> str:
        parts = []
        while count:
            if self._position >= len(self._segments[self._index]):
                if self._index + 1 >= len(self._segments):
                    raise self._past_end()
                self._index += 1
                self._position = 0
                flags = self.u8()
            width = 2 if flags & self.HIGH_BYTE else 1
            segment = self._segments[self._index]
            fit = min(count, (len(segment) - self._position) // width)
            if fit == 0:
                raise self._refusal.unreadable(f"Datei beschädigt ({self._what}: Zeichen geteilt)")
            raw = segment[self._position:self._position + fit * width]
            try:
                parts.append(raw.decode("utf-16-le" if width == 2 else "latin-1"))
            except UnicodeDecodeError as error:
                raise self._refusal.unreadable(f"Datei beschädigt ({self._what}: Zeichen ungültig)") from error
            self._position += fit * width
            count -= fit
        return "".join(parts)

    def _next_bytes(self) -> bytes:
        while self._position >= len(self._segments[self._index]):
            if self._index + 1 >= len(self._segments):
                raise self._past_end()
            self._index += 1
            self._position = 0
        return self._segments[self._index][self._position:]

    def _past_end(self):
        return self._refusal.unreadable(f"Datei beschädigt ({self._what} endet zu früh)")
