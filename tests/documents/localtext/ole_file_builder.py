"""Test support: writes a minimal valid OLE2 compound file (version 3, 512-byte sectors) from
{stream name: bytes} - streams below 4096 bytes go into the mini stream, larger ones into regular
sectors - so the readers of xls/doc/ppt can be tested without real office files.
cycle: name of a regular stream whose last sector is made to point back to its first (a FAT cycle)."""
from __future__ import annotations

import struct


class OleFileBuilder:
    SECTOR = 512
    MINI = 64
    CUTOFF = 4096
    END, FREE, FAT_SECTOR = 0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD

    @classmethod
    def build(cls, streams: dict[str, bytes], cycle: str | None = None) -> bytes:
        names = list(streams)
        mini_stream, mini_fat, mini_starts = bytearray(), [], {}
        for name in names:
            data = streams[name]
            if 0 < len(data) < cls.CUTOFF:
                count = -(-len(data) // cls.MINI)
                start = len(mini_stream) // cls.MINI
                mini_starts[name] = start
                mini_fat += [start + i + 1 for i in range(count - 1)] + [cls.END]
                mini_stream += data + bytes(count * cls.MINI - len(data))
        mini_fat_bytes = struct.pack(f"<{len(mini_fat)}I", *mini_fat)
        big = [name for name in names if len(streams[name]) >= cls.CUTOFF]
        directory_size = (len(names) + 1) * 128
        blobs = [("dir", directory_size), ("ministream", len(mini_stream)), ("minifat", len(mini_fat_bytes))]
        blobs += [(name, len(streams[name])) for name in big]
        content = sum(-(-size // cls.SECTOR) for _, size in blobs)
        fat_count = 1
        while fat_count * cls.SECTOR // 4 < content + fat_count:
            fat_count += 1
        fat = [cls.FAT_SECTOR] * fat_count
        starts = {}
        for key, size in blobs:
            count = -(-size // cls.SECTOR)
            if count == 0:
                starts[key] = cls.END
                continue
            starts[key] = len(fat)
            fat += [len(fat) + i + 1 for i in range(count - 1)] + [cls.END]
            if key == cycle:
                fat[-1] = starts[key]
        fat += [cls.FREE] * (fat_count * cls.SECTOR // 4 - len(fat))
        directory = cls._entry("Root Entry", 5, cls.FREE, cls.FREE, 1 if names else cls.FREE,
                               starts["ministream"], len(mini_stream))
        for index, name in enumerate(names, start=1):
            size = len(streams[name])
            start = mini_starts.get(name, starts.get(name, cls.END))
            right = index + 1 if index < len(names) else cls.FREE
            directory += cls._entry(name, 2, cls.FREE, right, cls.FREE, start, size)
        payload = {"dir": directory, "ministream": bytes(mini_stream), "minifat": mini_fat_bytes}
        payload.update({name: streams[name] for name in big})
        header = bytearray(512)
        header[:8] = bytes.fromhex("D0CF11E0A1B11AE1")
        struct.pack_into("<HHHHH", header, 0x18, 0x3E, 3, 0xFFFE, 9, 6)
        struct.pack_into("<IIIIIIIII", header, 0x2C, fat_count, starts["dir"], 0, cls.CUTOFF,
                         starts["minifat"], -(-len(mini_fat_bytes) // cls.SECTOR), cls.END, 0, 0)
        difat = list(range(fat_count)) + [cls.FREE] * (109 - fat_count)
        struct.pack_into("<109I", header, 0x4C, *difat)
        body = struct.pack(f"<{len(fat)}I", *fat)
        for key, _ in blobs:
            data = payload[key]
            body += data + bytes(-len(data) % cls.SECTOR)
        return bytes(header) + body

    @staticmethod
    def _entry(name: str, kind: int, left: int, right: int, child: int, start: int, size: int) -> bytes:
        raw = bytearray(128)
        encoded = name.encode("utf-16-le")
        raw[:len(encoded)] = encoded
        struct.pack_into("<HBB", raw, 64, len(encoded) + 2, kind, 1)
        struct.pack_into("<III", raw, 68, left, right, child)
        struct.pack_into("<IQ", raw, 116, start, size)
        return bytes(raw)
