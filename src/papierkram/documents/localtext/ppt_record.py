"""The header of one record of a PowerPoint 97-2003 stream: kind (recType), instance (recInstance),
container (recVer == 0xF), start (offset of the header) and end (offset behind the record)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PptRecord:
    kind: int
    instance: int
    container: bool
    start: int
    end: int

    @property
    def body(self) -> int:
        return self.start + 8
