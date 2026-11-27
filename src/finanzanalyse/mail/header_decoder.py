"""Tolerant decoding of mail headers and text payloads: RFC 2047 encoded words, unknown or wrong
charsets, raw 8-bit headers. Never raises for bad input - it degrades to replacement chars."""
from __future__ import annotations

import codecs
import email.header
import email.utils
import re


class HeaderDecoder:
    FALLBACK = "cp1252"   # raw 8-bit German mail is usually Windows-1252 / Latin-1
    ALIASES = {"unknown-8bit": "cp1252", "x-unknown": "cp1252", "iso-8859-8-i": "iso-8859-8",
               "ks_c_5601-1987": "cp949", "x-user-defined": "cp1252", "utf8": "utf-8",
               "iso-8859-1": "cp1252", "latin1": "cp1252", "us-ascii": "cp1252", "ascii": "cp1252"}
    SPACE = re.compile(r"\s+")

    @classmethod
    def charset(cls, name: str | None) -> str:
        """a Python codec for a declared charset (unknown names -> the fallback)"""
        name = (name or "").strip().strip('"').lower()
        name = cls.ALIASES.get(name, name)
        if not name:
            return cls.FALLBACK
        try:
            return codecs.lookup(name).name
        except LookupError:
            return cls.FALLBACK

    @classmethod
    def bytes_to_text(cls, data: bytes, declared: str | None = None) -> str:
        """decode a payload: declared charset, else UTF-8 if it is valid, else the fallback"""
        if declared:
            try:
                return data.decode(cls.charset(declared))
            except (UnicodeDecodeError, LookupError):
                pass
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return data.decode(cls.FALLBACK, errors="replace")

    @classmethod
    def decode(cls, value) -> str:
        """a header value (str from compat32, may hold surrogate-escaped 8-bit) as clean text"""
        if value is None:
            return ""
        if isinstance(value, email.header.Header):
            value = str(value)
        raw = str(value)
        if any("\udc80" <= ch <= "\udcff" for ch in raw):  # 8-bit bytes in a header
            raw = cls.bytes_to_text(raw.encode("ascii", "surrogateescape"))
        try:
            parts = email.header.decode_header(raw)
        except (ValueError, AssertionError, LookupError):
            return cls.SPACE.sub(" ", raw).strip()
        out = []
        for chunk, charset in parts:
            if isinstance(chunk, bytes):
                out.append(cls.bytes_to_text(chunk, charset))
            else:
                out.append(chunk)
        text = "".join(out) if len(parts) > 1 else (out[0] if out else "")
        return cls.SPACE.sub(" ", text).strip()

    @classmethod
    def addresses(cls, value) -> list[tuple[str, str]]:
        """[(display name, address lowercase)] of an address header"""
        if value is None:
            return []
        decoded = cls.decode(value)
        try:
            pairs = email.utils.getaddresses([decoded])
        except (ValueError, IndexError):
            return []
        return [(name.strip(), addr.strip().lower()) for name, addr in pairs if addr or name]
