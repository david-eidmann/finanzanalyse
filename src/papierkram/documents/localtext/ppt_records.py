"""Records of the 'PowerPoint Document' stream (MS-PPT 2.3.1): 8-byte header (recVer 4 bits,
recInstance 12 bits, recType u16, recLen u32), a container when recVer == 0xF. at(offset) reads one
record header, children(record) its direct children, descendants(record) all records below it in
document order (walked with an explicit stack, so no nesting depth can overflow). Every record must
lie inside its parent and the stream - otherwise UnreadableDocumentError."""
from __future__ import annotations

import struct
from collections.abc import Iterator

from .ole_refusal import OleRefusal
from .ppt_record import PptRecord


class PptRecords:
    def __init__(self, stream: bytes, refusal: OleRefusal):
        self.stream = stream
        self._refusal = refusal

    def at(self, offset: int, limit: int | None = None) -> PptRecord:
        limit = len(self.stream) if limit is None else limit
        if offset < 0 or offset + 8 > limit:
            raise self._refusal.unreadable(f"Datei beschädigt (Datensatz an Stelle {offset} fehlt)")
        version_instance, kind, length = struct.unpack_from("<HHI", self.stream, offset)
        if offset + 8 + length > limit:
            raise self._refusal.unreadable(f"Datei beschädigt (Datensatz {kind:#06x} an Stelle {offset} zu lang)")
        return PptRecord(kind, version_instance >> 4, version_instance & 0x0F == 0x0F, offset, offset + 8 + length)

    def data(self, record: PptRecord) -> bytes:
        return self.stream[record.body:record.end]

    def children(self, record: PptRecord) -> Iterator[PptRecord]:
        position = record.body
        while position < record.end:
            child = self.at(position, record.end)
            yield child
            position = child.end

    def descendants(self, record: PptRecord) -> Iterator[PptRecord]:
        pending = [record.end]
        position = record.body
        while pending:
            if position >= pending[-1]:
                pending.pop()
                continue
            child = self.at(position, pending[-1])
            yield child
            if child.container:
                pending.append(child.end)
                position = child.body
            else:
                position = child.end
