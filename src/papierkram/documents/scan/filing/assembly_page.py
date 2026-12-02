"""One page of an assembled document: which raw feed and page it comes from, and the rotation (degrees
clockwise, the PDF /Rotate value) that makes it upright."""
from __future__ import annotations

from dataclasses import dataclass

from ..feed_record import FeedRecord


@dataclass(frozen=True)
class AssemblyPage:
    feed: FeedRecord
    number: int             # 1-based page of the feed
    rotation: int = 0
    hash: str = ""

    def __post_init__(self):
        if self.rotation % 90:
            raise ValueError(f"Drehung {self.rotation} ist kein Vielfaches von 90")
        object.__setattr__(self, "rotation", self.rotation % 360)
