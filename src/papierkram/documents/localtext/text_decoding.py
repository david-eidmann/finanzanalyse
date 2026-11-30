"""Bytes of a text file -> str, the one rule of the local readers (csv, html without a charset, ics,
pass.json, pass.strings): UTF-16 with a byte order mark, else UTF-8 (a BOM is dropped), else Windows-1252
with replacement characters (require_text refuses binary data first); line ends CRLF and CR become LF. Nothing is stripped."""
from __future__ import annotations

from ..transcription.errors import UnreadableDocumentError


class TextDecoding:
    UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")

    @classmethod
    def require_text(cls, data: bytes, name: str) -> None:
        """a file that is no text (a renamed picture, a binary) is refused instead of decoded as garbage:
        a NUL byte (not in UTF-16 with a BOM) or more than 2 % control bytes other than tab and line ends"""
        if data.startswith(cls.UTF16_BOMS):
            return
        sample = data[:200_000]
        controls = sum(1 for b in sample if b < 32 and b not in (9, 10, 12, 13, 27))
        if b"\x00" in sample or controls * 50 > len(sample):
            raise UnreadableDocumentError(f"{name}: enthält Binärdaten, keinen Text - die Endung stimmt nicht")

    @classmethod
    def decode(cls, data: bytes) -> str:
        text = None
        if data.startswith(cls.UTF16_BOMS):
            try:
                text = data.decode("utf-16")
            except UnicodeDecodeError:
                text = None
        if text is None:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("cp1252", errors="replace")
        return text.replace("\r\n", "\n").replace("\r", "\n")
