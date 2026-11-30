"""Reader of an OLE2 compound file (MS-CFB; the container of xls, doc and ppt) with the standard library.

OleCompoundFile(data, refusal): header, DIFAT, FAT, directory and mini stream are checked when the
object is built; streams() -> the stream paths ('Workbook', 'ObjectPool/_123/Ole'), has(path),
read(path) -> bytes. Built for hostile input: every sector chain is bounded by the number of sectors
the file can hold and stops on a cycle, every offset is checked, a stream over
LocalTextLimits.MAX_PART_BYTES raises DocumentTooLargeError; everything inconsistent raises
UnreadableDocumentError (refusal.unreadable) - nothing is guessed."""
from __future__ import annotations

import struct

from .local_text_limits import LocalTextLimits
from .ole_directory_entry import OleDirectoryEntry
from .ole_refusal import OleRefusal


class OleCompoundFile:
    MAGIC = bytes.fromhex("D0CF11E0A1B11AE1")
    HEADER_SIZE = 512
    HEADER_DIFAT = 109
    MAX_REGULAR_SECTOR = 0xFFFFFFFA
    END_OF_CHAIN = 0xFFFFFFFE
    FREE_SECTOR = 0xFFFFFFFF

    def __init__(self, data: bytes, refusal: OleRefusal):
        self._data = data
        self._refusal = refusal
        if len(data) < self.HEADER_SIZE or data[:8] != self.MAGIC:
            raise refusal.unreadable("keine Office-Datei im alten Format (kein OLE2-Container)")
        (self._major, byte_order, sector_shift, mini_shift) = struct.unpack_from("<HHHH", data, 0x1A)
        if byte_order != 0xFFFE or (self._major, sector_shift) not in ((3, 9), (4, 12)) or mini_shift != 6:
            raise self._broken(f"Kopf ungültig (Version {self._major}, Sektor 2^{sector_shift})")
        self._sector_size = 1 << sector_shift
        self._mini_size = 1 << mini_shift
        (fat_count, dir_start, _, self._cutoff, mini_fat_start, mini_fat_count, difat_start,
         difat_count) = struct.unpack_from("<IIIIIIII", data, 0x2C)
        if self._cutoff != 4096:
            raise self._broken(f"Grenze des Mini-Streams {self._cutoff}")
        self._sector_count = max(0, (len(data) - self._sector_size + self._sector_size - 1)
                                 // self._sector_size)
        self._fat = self._read_fat(fat_count, difat_start, difat_count)
        self._entries = self._read_directory(dir_start)
        self._paths = self._walk_tree()
        root = self._entries[0]
        self._mini_stream = self._chain_bytes(root.start, root.size, self._fat, self._sector_size,
                                              self._sector, "Mini-Stream")
        mini_fat_bytes = self._chain_bytes(mini_fat_start, mini_fat_count * self._sector_size, self._fat,
                                           self._sector_size, self._sector, "Mini-FAT") \
            if mini_fat_count else b""
        self._mini_fat = self._entries_of(mini_fat_bytes)

    def streams(self) -> tuple[str, ...]:
        return tuple(path for path, _ in self._paths.values())

    def has(self, path: str) -> bool:
        """names compare without case, as MS-CFB says ('Workbook' == 'WORKBOOK')"""
        return path.casefold() in self._paths

    def read(self, path: str) -> bytes:
        if not self.has(path):
            raise self._refusal.unreadable(f"Teil '{path}' fehlt")
        entry = self._entries[self._paths[path.casefold()][1]]
        if entry.size > len(self._data):
            raise self._broken(f"Teil '{path}' größer als die Datei")
        if entry.size > LocalTextLimits.MAX_PART_BYTES:
            raise self._refusal.too_large(f"der Teil '{path}'", entry.size, LocalTextLimits.MAX_PART_BYTES)
        if entry.size < self._cutoff:
            return self._chain_bytes(entry.start, entry.size, self._mini_fat, self._mini_size,
                                     self._mini_sector, path)
        return self._chain_bytes(entry.start, entry.size, self._fat, self._sector_size, self._sector, path)

    # ---- sectors and chains

    def _broken(self, what: str):
        return self._refusal.unreadable(f"Datei beschädigt ({what})")

    def _sector(self, number: int) -> bytes:
        start = (number + 1) * self._sector_size
        if number >= self._sector_count or start >= len(self._data):
            raise self._broken(f"Sektor {number} liegt hinter dem Dateiende")
        return self._data[start:start + self._sector_size]

    def _mini_sector(self, number: int) -> bytes:
        start = number * self._mini_size
        if start + self._mini_size > len(self._mini_stream):
            raise self._broken(f"Mini-Sektor {number} liegt hinter dem Mini-Stream")
        return self._mini_stream[start:start + self._mini_size]

    @staticmethod
    def _entries_of(raw: bytes) -> list[int]:
        return list(struct.unpack(f"<{len(raw) // 4}I", raw[:len(raw) // 4 * 4]))

    def _chain(self, start: int, table: list[int], what: str) -> list[int]:
        """the sector numbers of a chain; stops on a cycle or an entry outside the table"""
        sectors: list[int] = []
        seen: set[int] = set()
        current = start
        while current != self.END_OF_CHAIN:
            if current > self.MAX_REGULAR_SECTOR or current >= len(table):
                raise self._broken(f"Kette von {what} zeigt auf Sektor {current:#x}")
            if current in seen:
                raise self._broken(f"Kette von {what} läuft im Kreis")
            seen.add(current)
            sectors.append(current)
            current = table[current]
        return sectors

    def _chain_bytes(self, start: int, size: int, table: list[int], sector_size: int, sector_of,
                     what: str) -> bytes:
        if size == 0:
            return b""
        needed = (size + sector_size - 1) // sector_size
        sectors = self._chain(start, table, what)
        if len(sectors) < needed:
            raise self._broken(f"{what} ist kürzer als angegeben")
        data = b"".join(sector_of(number) for number in sectors[:needed])
        if len(data) < size:
            raise self._broken(f"{what} endet vor seiner Länge")
        return data[:size]

    def _read_fat(self, fat_count: int, difat_start: int, difat_count: int) -> list[int]:
        if fat_count > self._sector_count or difat_count > self._sector_count:
            raise self._broken(f"{fat_count} FAT-Sektoren angegeben")
        difat = self._entries_of(self._data[0x4C:0x4C + 4 * self.HEADER_DIFAT])
        current, seen = difat_start, set()
        per_sector = self._sector_size // 4 - 1
        for _ in range(difat_count):
            if current > self.MAX_REGULAR_SECTOR or current in seen:
                raise self._broken("DIFAT-Kette ungültig")
            seen.add(current)
            entries = self._entries_of(self._sector(current))
            difat.extend(entries[:per_sector])
            current = entries[per_sector]
        fat_sectors = [number for number in difat[:max(fat_count, self.HEADER_DIFAT)]
                       if number != self.FREE_SECTOR][:fat_count]
        if len(fat_sectors) != fat_count or any(n > self.MAX_REGULAR_SECTOR for n in fat_sectors):
            raise self._broken("FAT-Verzeichnis unvollständig")
        return self._entries_of(b"".join(self._sector(number) for number in fat_sectors))

    def _read_directory(self, start: int) -> list[OleDirectoryEntry | None]:
        raw = b"".join(self._sector(number) for number in self._chain(start, self._fat, "Verzeichnis"))
        entries: list[OleDirectoryEntry | None] = []
        for offset in range(0, len(raw) - OleDirectoryEntry.SIZE + 1, OleDirectoryEntry.SIZE):
            try:
                entries.append(OleDirectoryEntry.parse(raw[offset:offset + OleDirectoryEntry.SIZE],
                                                       self._major))
            except (ValueError, UnicodeDecodeError) as error:
                raise self._broken(f"Verzeichniseintrag {len(entries)}: {error}") from error
        if not entries or entries[0] is None or entries[0].kind != OleDirectoryEntry.ROOT:
            raise self._broken("kein Wurzeleintrag")
        return entries

    def _walk_tree(self) -> dict[str, tuple[str, int]]:
        """folded path -> (path, entry index) of every stream; each entry is visited at most once"""
        paths: dict[str, tuple[str, int]] = {}
        seen: set[int] = {0}
        pending = [(self._entries[0].child, "")]
        while pending:
            index, prefix = pending.pop()
            if index == OleDirectoryEntry.NOSTREAM:
                continue
            if index >= len(self._entries) or index in seen or self._entries[index] is None:
                raise self._broken(f"Verzeichnisbaum ungültig bei Eintrag {index}")
            seen.add(index)
            entry = self._entries[index]
            pending.append((entry.left, prefix))
            pending.append((entry.right, prefix))
            if entry.kind == OleDirectoryEntry.STREAM:
                path = prefix + entry.name
                if path.casefold() in paths:
                    raise self._broken(f"Teil '{path}' doppelt")
                paths[path.casefold()] = (path, index)
            elif entry.kind == OleDirectoryEntry.STORAGE:
                pending.append((entry.child, f"{prefix}{entry.name}/"))
            else:
                raise self._broken("zweiter Wurzeleintrag")
        return paths
