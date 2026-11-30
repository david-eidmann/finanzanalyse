"""Whether a series that starts (or ends) is only the continuation of another one: the bank spelled the
payee differently from some date on (statement format changed), a new mandate or IBAN split a contract.
Then the other series ends (or starts) within about two intervals with a similar amount and the same
interval - and neither 'new' nor 'ended' is news."""
from __future__ import annotations

import datetime as dt
from collections.abc import Iterable

from .recurring_series import RecurringSeries


class SeriesContinuation:
    AMOUNT_TOLERANCE = 0.2
    SLACK_DAYS = 20

    def __init__(self, series: Iterable[RecurringSeries]):
        self.series = [s for s in series if s.is_periodic]

    def predecessor(self, series: RecurringSeries) -> RecurringSeries | None:
        """an earlier series that stopped where this one begins"""
        return next((t for t in self.series if self._alike(series, t) and t.first_seen < series.first_seen
                     and self._near(t.last_seen, series.first_seen, series.interval_months)), None)

    def successor(self, series: RecurringSeries) -> RecurringSeries | None:
        """a later series that begins where this one stopped"""
        return next((t for t in self.series if self._alike(series, t) and t.last_seen > series.last_seen
                     and self._near(series.last_seen, t.first_seen, series.interval_months)), None)

    def _alike(self, a: RecurringSeries, b: RecurringSeries) -> bool:
        if a is b or a.key == b.key or a.direction != b.direction or a.interval_months != b.interval_months:
            return False
        return abs(a.typical_cents - b.typical_cents) <= self.AMOUNT_TOLERANCE * max(a.typical_cents, b.typical_cents)

    def _near(self, last: dt.date, first: dt.date, months: int) -> bool:
        gap = (first - last).days
        return -months * 31 <= gap <= 2 * months * 31 + self.SLACK_DAYS
