"""Status of a series against the data horizon of its account(s).

ended    the next expected payment is overdue by more than one full interval (yearly: 60 days)
overdue  past the date tolerance, not yet ended: should have come and did not
new      first payment within the last 100 days before the horizon and later than the data start plus
         one interval (a series that begins with the data is not new)
active   otherwise"""
from __future__ import annotations

import datetime as dt

from .interval import Interval


class SeriesStatus:
    NEW_DAYS = 100
    IRREGULAR_START_DAYS = 30

    def __init__(self, horizon: dt.date, start: dt.date):
        self.horizon = horizon
        self.start = start

    def periodic(self, interval: Interval, first_seen: dt.date, next_expected: dt.date) -> str:
        if interval.is_ended(next_expected, self.horizon):
            return "ended"
        if interval.is_overdue(next_expected, self.horizon):
            return "overdue"
        return "new" if self._is_new(first_seen, interval.slot_date(self.start, 1)) else "active"

    def irregular(self, first_seen: dt.date) -> str:
        return "new" if self._is_new(first_seen, self.start + dt.timedelta(days=self.IRREGULAR_START_DAYS)) else "active"

    def began_with_data(self, interval: Interval, first_seen: dt.date) -> bool:
        """the series may have begun before the data does"""
        return first_seen <= interval.slot_date(self.start, 1)

    def _is_new(self, first_seen: dt.date, earliest: dt.date) -> bool:
        return (self.horizon - first_seen).days < self.NEW_DAYS and first_seen > earliest
