"""What the grouping needs of one page place, read from a place-like object (SPINE's PagePlace or a test
double): place.record (hash, local, check, readings, reading, rotation), place.feed (nr, blocked), place.number,
place.ref. The page class is AI's PageVerdict.kind(record) (never empty when any opinion saw content). Keeps
the grouping independent of where the records come from. The answer is that of the reading before any tie-break
(record.raw_reading), so a tie-break of numbers never changes a grouping window's input or cache key."""
from __future__ import annotations

from dataclasses import dataclass

from ..ai.page_verdict import PageVerdict


@dataclass(frozen=True)
class PageView:
    hash: str
    ref: str                    # '12.3'
    feed_nr: int
    number: int
    position: int               # index in the global scan sequence
    kind: str                   # final class without manual decisions (reading > check > local)
    rotation: int
    answer: dict | None         # the current reading's answer, None if not read
    blocked: bool = False       # the feed never goes to the API (filed locally by FILE)

    @classmethod
    def of(cls, place, position: int) -> "PageView":
        record = place.record
        # the reading before any tie-break (PageVerdict.raw_reading): a tie-break never changes a window's input
        reading = getattr(record, "raw_reading", None) if hasattr(record, "raw_reading")             else getattr(record, "reading", None)
        return cls(hash=record.hash, ref=place.ref, feed_nr=place.feed.nr, number=place.number, position=position,
                   kind=PageVerdict.kind(record), rotation=int(record.rotation or 0),
                   answer=dict(reading.answer) if reading is not None else None,
                   blocked=bool(getattr(place.feed, "blocked", "")))

    @classmethod
    def all(cls, places) -> list["PageView"]:
        return [cls.of(place, i) for i, place in enumerate(places)]

    def field(self, name: str, default=""):
        if not self.answer:
            return default
        value = self.answer.get(name, default)
        return default if value is None else value

    @property
    def is_separator(self) -> bool:
        return self.kind == "trenner"
