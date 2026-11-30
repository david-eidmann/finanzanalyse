"""Thunderbird's per-message flags in the mbox: 'X-Mozilla-Status: 0009' (hex). Bit 0x0008
(MSG_FLAG_EXPUNGED) marks a message deleted in Thunderbird but still in the file until the folder
is compacted. Thunderbird rewrites these lines in place (same length) when flags change."""
from __future__ import annotations

import re


class MozillaStatus:
    LINE = re.compile(rb"^X-Mozilla-Status:[ \t]*([0-9A-Fa-f]{1,4})", re.MULTILINE)
    EXPUNGED = 0x0008
    PROBE_BYTES = 4096   # the status line is among the first headers Thunderbird writes

    def __init__(self, flags: int | None):
        self.flags = flags

    @classmethod
    def from_header_bytes(cls, headers: bytes) -> "MozillaStatus":
        m = cls.LINE.search(headers)
        return cls(int(m.group(1), 16) if m else None)

    @property
    def deleted(self) -> bool:
        return self.flags is not None and bool(self.flags & self.EXPUNGED)
