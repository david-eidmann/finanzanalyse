"""The records of one substream of an Excel BIFF8 stream (MS-XLS 2.1.4), from its BOF up to and
including its EOF; the CONTINUE records after a record are attached to it (BiffRecord.continues).
A header or a record that runs past the end of the stream raises UnreadableDocumentError, and so does
a substream without EOF."""
from __future__ import annotations

import struct
from collections.abc import Iterator

from .biff_record import BiffRecord
from .ole_refusal import OleRefusal


class BiffRecords:
    CONTINUE = 0x003C
    EOF = 0x000A
    MAX_LENGTH = 8224

    def __init__(self, stream: bytes, refusal: OleRefusal):
        self._stream = stream
        self._refusal = refusal

    def substream(self, offset: int) -> Iterator[BiffRecord]:
        pending: BiffRecord | None = None
        position = offset
        while True:
            kind, data = self._raw(position)
            if kind == self.CONTINUE and pending is not None:
                pending = BiffRecord(pending.kind, pending.offset, pending.data, pending.continues + (data,))
            else:
                if pending is not None:
                    yield pending
                pending = BiffRecord(kind, position, data)
                if kind == self.EOF:
                    yield pending
                    return
            position += 4 + len(data)
            if position >= len(self._stream):
                raise self._refusal.unreadable(
                    f"Tabellen-Datenstrom endet ohne Abschluss (ab Stelle {offset})")

    def _raw(self, position: int) -> tuple[int, bytes]:
        if position < 0 or position + 4 > len(self._stream):
            raise self._refusal.unreadable(f"Datei beschädigt (Datensatz an Stelle {position} fehlt)")
        kind, length = struct.unpack_from("<HH", self._stream, position)
        if length > self.MAX_LENGTH or position + 4 + length > len(self._stream):
            raise self._refusal.unreadable(
                f"Datei beschädigt (Datensatz {kind:#06x} an Stelle {position} zu lang)")
        return kind, self._stream[position + 4:position + 4 + length]
