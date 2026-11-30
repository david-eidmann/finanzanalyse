"""The shared string table of an Excel workbook (SST record + CONTINUE, MS-XLS 2.4.265): the texts
LABELSST cells point to. All of its strings must be readable, or the workbook is refused."""
from __future__ import annotations

from .biff_record import BiffRecord
from .biff_string_reader import BiffStringReader
from .ole_refusal import OleRefusal


class XlsSharedStrings:
    @staticmethod
    def parse(record: BiffRecord, refusal: OleRefusal) -> tuple[str, ...]:
        reader = BiffStringReader(record.segments, refusal, "Tabelle der Texte")
        reader.u32()
        unique = reader.u32()
        if unique > sum(len(segment) for segment in record.segments) // 3:
            raise refusal.unreadable(f"Datei beschädigt ({unique} Texte angegeben)")
        return tuple(reader.rich_string() for _ in range(unique))
