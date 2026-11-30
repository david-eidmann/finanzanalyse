"""Test support: writes the streams of a minimal Word 97 document (invented text): a FIB with the
story lengths and the CLX pointer, the text as pieces (one byte per character when the piece is
Latin-1 compressible, else UTF-16LE), the piece table in '1Table'. For OleFileBuilder.build."""
from __future__ import annotations

import struct


class DocFileBuilder:
    TEXT_START = 1536

    @classmethod
    def streams(cls, pieces: list[str], main_chars: int, footnote_chars: int = 0, version: int = 193,
                encrypted: bool = False, stories: dict[int, int] | None = None) -> dict[str, bytes]:
        """stories: further story lengths by FibRgLw97 index (7 comments, 8 endnotes, 9 text boxes,
        10 header text boxes), their text following the footnotes in that order"""
        text, entries, cp = bytearray(), [], 0
        for piece in pieces:
            offset = cls.TEXT_START + len(text)
            try:
                text += piece.encode("cp1252")
                entries.append((cp, offset * 2 | 0x40000000))
            except UnicodeEncodeError:
                text += piece.encode("utf-16-le")
                entries.append((cp, offset))
            cp += len(piece)
        plc = struct.pack(f"<{len(entries) + 1}I", *[start for start, _ in entries], cp)
        plc += b"".join(struct.pack("<HIH", 0, fc, 0) for _, fc in entries)
        clx = b"\x01\x02\x00\xaa\xbb" + b"\x02" + struct.pack("<I", len(plc)) + plc
        fib = bytearray(cls.TEXT_START)
        flags = 0x0200 | (0x0100 if encrypted else 0)
        struct.pack_into("<HHHHHH", fib, 0, 0xA5EC, version, 0, 0, 0, flags)
        struct.pack_into("<H", fib, 32, 14)
        lengths = [0] * 22
        lengths[3], lengths[4] = main_chars, footnote_chars
        for index, chars in (stories or {}).items():
            lengths[index] = chars
        struct.pack_into("<H22i", fib, 32 + 2 + 28, 22, *lengths)
        blob = 32 + 2 + 28 + 2 + 88
        struct.pack_into("<H", fib, blob, 93)
        struct.pack_into("<II", fib, blob + 2 + 8 * 33, 16, len(clx))
        return {"WordDocument": bytes(fib) + bytes(text), "1Table": bytes(16) + clx}
