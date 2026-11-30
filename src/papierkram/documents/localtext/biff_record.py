"""One record of an Excel BIFF8 stream: kind (record id), offset of its header in the stream, its
data, and the data of the CONTINUE records that follow it (a long SST or STRING goes on there)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BiffRecord:
    kind: int
    offset: int
    data: bytes
    continues: tuple[bytes, ...] = ()

    @property
    def segments(self) -> tuple[bytes, ...]:
        return (self.data,) + self.continues
