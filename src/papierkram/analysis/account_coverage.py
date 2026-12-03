"""What the imported files of one bank account cover - every figure of the analysis names this."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

Span = tuple[dt.date, dt.date]


@dataclass(frozen=True)
class AccountCoverage:
    account_id: int
    kind: str                           # giro | loan | clearing | ...
    label: str                          # 'Girokonto Sparkasse 123'
    bookings: int
    first_booking: dt.date | None
    last_booking: dt.date | None
    complete: tuple[Span, ...] = ()     # periods with debits and credits
    debits_only: tuple[Span, ...] = ()  # periods known only from exports filtered to debits
    uncovered: tuple[Span, ...] = ()    # holes between complete periods
    balance: tuple[dt.date, int] | None = None   # latest known balance carried forward: (day, cents)
    closed_on: dt.date | None = None    # the account was closed that day ('papierkram konto schliessen')

    def needed_until(self, day: dt.date) -> dt.date:
        """the last day up to 'day' this account can have data for: a closed account books nothing after
        its closing day, so nothing of it can be missing there"""
        return min(day, self.closed_on) if self.closed_on else day

    @property
    def complete_from(self) -> dt.date | None:
        """first day from which debits and credits are both known without a hole up to the end"""
        if not self.complete:
            return None
        spans = sorted(self.complete)
        start = spans[-1][0]
        for a, b in reversed(spans[:-1]):
            if (start - b).days > 1:
                break
            start = min(start, a)
        return start

    @property
    def end(self) -> dt.date | None:
        """last day the data reaches (end of the latest file period, at least the last booking)"""
        ends = [b for _, b in self.complete + self.debits_only]
        if self.last_booking:
            ends.append(self.last_booking)
        return max(ends, default=None)

    @property
    def start(self) -> dt.date | None:
        starts = [a for a, _ in self.complete + self.debits_only]
        if self.first_booking:
            starts.append(self.first_booking)
        return min(starts, default=None)
