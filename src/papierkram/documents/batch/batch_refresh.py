"""What one BatchDesk.refresh() did: requests fetched (succeeded, now in the inbox), requests lost (expired,
errored, canceled - not billed, asked again), entries still open (running, or an unclear submit whose
candidate still runs) and German notes for the run report."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class BatchRefresh:
    fetched: int = 0
    lost: int = 0
    open: int = 0
    closed: int = 0                    # entries that left the book (fetched, adopted or dropped)
    notes: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.fetched or self.lost or self.closed)
