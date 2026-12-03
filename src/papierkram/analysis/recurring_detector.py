"""Finds recurring payments (contracts, subscriptions, salary, savings plans, habitual shops) in the
bookings: StreamSplitter cuts them into streams per counterparty and direction (split by mandate where
a counterparty uses several), StreamAnalyser fits periods and phases, judges and builds the series.

horizon[account_id]: last day the data of that account reaches - only against it a series can be
overdue or ended. start[account_id]: first day of the data (default: the account's first booking) -
a series beginning right at the start is not new and its first price level held an unknown time.
closed[account_id]: closing day of a closed account - a series living only on closed accounts whose next
payment would fall after the closing has ended (it cannot come any more).
The result is sorted by annual_cents descending, then key, and does not depend on the input order.
Series keys and their discriminator: see SeriesKey."""
from __future__ import annotations

import datetime as dt
from typing import Iterable, Mapping

from .booking import Booking
from .counterparty import Counterparty
from .recurring_series import RecurringSeries
from .series_builder import SeriesBuilder
from .stream_analyser import StreamAnalyser
from .stream_splitter import StreamSplitter


class RecurringDetector:
    def __init__(self, horizon: Mapping[int, dt.date], start: Mapping[int, dt.date] | None = None,
                 closed: Mapping[int, dt.date] | None = None):
        self.horizon = dict(horizon)
        self.start = dict(start or {})
        self.closed = dict(closed or {})

    def detect(self, entries: Iterable[tuple[Booking, Counterparty]]) -> list[RecurringSeries]:
        streams = StreamSplitter().split(entries)
        start = dict(self.start)
        for stream in streams:
            for b in stream.bookings:
                if b.account_id not in self.start:
                    start[b.account_id] = min(start.get(b.account_id, b.booking_date), b.booking_date)
        analyser = StreamAnalyser(SeriesBuilder(self.horizon, start, self.closed))
        found = [series for stream in streams for series in analyser.series(stream)]
        return sorted(found, key=lambda s: (-s.annual_cents, s.key))
