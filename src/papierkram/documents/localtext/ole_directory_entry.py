"""One 128-byte entry of the directory of an OLE2 compound file (MS-CFB 2.6): a storage, a stream or
the root. Siblings form a tree (left/right), a storage points to its first child; NOSTREAM = none."""
from __future__ import annotations

import struct
from dataclasses import dataclass


@dataclass(frozen=True)
class OleDirectoryEntry:
    STORAGE = 1
    STREAM = 2
    ROOT = 5
    NOSTREAM = 0xFFFFFFFF
    SIZE = 128

    name: str
    kind: int
    left: int
    right: int
    child: int
    start: int
    size: int

    @classmethod
    def parse(cls, raw: bytes, major_version: int) -> "OleDirectoryEntry | None":
        """None for an unused slot; raises ValueError for a malformed name"""
        kind = raw[66]
        if kind not in (cls.STORAGE, cls.STREAM, cls.ROOT):
            return None
        name_bytes = struct.unpack_from("<H", raw, 64)[0]
        if name_bytes % 2 or not 2 <= name_bytes <= 64:
            raise ValueError(f"Namenslänge {name_bytes}")
        name = raw[:name_bytes - 2].decode("utf-16-le")
        left, right, child = struct.unpack_from("<III", raw, 68)
        start = struct.unpack_from("<I", raw, 116)[0]
        size = struct.unpack_from("<Q", raw, 120)[0]
        if major_version == 3:
            size &= 0xFFFFFFFF
        return cls(name, kind, left, right, child, start, size)
