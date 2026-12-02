"""A page at its place in the global page sequence: feed (in scan order) and page number. The same page
record occurs at two places when the same page lies in two feeds."""
from __future__ import annotations

from dataclasses import dataclass

from .feed_record import FeedRecord
from .page_record import PageRecord


@dataclass(frozen=True)
class PagePlace:
    feed: FeedRecord
    number: int                  # 1-based page of the feed
    record: PageRecord
    position: int = 0            # 0-based index in the global page sequence

    @property
    def ref(self) -> str:
        """the reference Gunnar and the commands use: '<feed nr>.<page>', e.g. '12.3'"""
        return f"{self.feed.nr}.{self.number}"
