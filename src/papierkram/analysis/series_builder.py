"""Turns an accepted candidate (or the habitual rest of a stream) into a RecurringSeries.

A series is judged against the latest horizon of the accounts its bookings live on and the earliest
start of those accounts (start falls back to the account's first booking when not given). A series whose
accounts are all closed has ended once its next payment would fall after the latest closing day.

annual_cents: fixed/stepped = typical * 12 / interval; variable = mean of the payments of the last
twelve months (at most 12 / interval slots) * 12 / interval, i.e. the sum of the last year, scaled up
for a younger series; irregular = sum of the last 365 days before the horizon."""
from __future__ import annotations

import datetime as dt
import statistics
from typing import Mapping, Sequence

from .amount_levels import AmountLevels
from .booking import Booking
from .payment_stream import PaymentStream
from .recurring_series import RecurringSeries
from .series_candidate import SeriesCandidate
from .series_key import SeriesKey
from .series_status import SeriesStatus

YEAR_DAYS = 365


class SeriesBuilder:
    def __init__(self, horizon: Mapping[int, dt.date], start: Mapping[int, dt.date],
                 closed: Mapping[int, dt.date] | None = None):
        self.horizon = horizon
        self.start = start
        self.closed = closed or {}

    def horizon_of(self, bookings: Sequence[Booking]) -> dt.date:
        missing = sorted({b.account_id for b in bookings} - set(self.horizon))
        if missing:
            raise ValueError(f"kein Datenhorizont für Konto {missing} (Buchung {bookings[0].id})")
        return max(self.horizon[b.account_id] for b in bookings)

    def periodic(self, stream: PaymentStream, candidate: SeriesCandidate) -> RecurringSeries:
        fit, levels = candidate.fit, candidate.levels
        members = fit.members
        months = fit.interval.months
        status = self._status(members)
        state = status.periodic(fit.interval, members[0].booking_date, fit.next_expected)
        closed = self._closed_on(members)
        if closed is not None and fit.next_expected > closed:
            state = "ended"
        if levels.kind == "variable":
            recent = [AmountLevels.cents(b) for b in fit.primary_bookings[-(12 // months):]]
            annual = round(statistics.fmean(recent) * 12 / months)
            steps = ()
        else:
            annual = round(levels.typical_cents * 12 / months)
            steps = levels.price_steps(status.began_with_data(fit.interval, members[0].booking_date))
        return RecurringSeries(
            key=f"{stream.key_prefix}|{months}|{SeriesKey.discriminator(stream.mandate, fit.primary_bookings[0])}",
            counterparty=stream.counterparty, direction=stream.direction, interval_months=months,
            bookings=members, typical_cents=levels.typical_cents, amount_kind=levels.kind, annual_cents=annual,
            first_seen=members[0].booking_date, last_seen=members[-1].booking_date,
            next_expected=None if state == "ended" else fit.next_expected, status=state, price_steps=steps,
            double_payments=tuple(tuple(sorted((p.id, e.id))) for p, e in fit.doubles),
            skipped=fit.skipped, confidence=candidate.confidence)

    def irregular(self, stream: PaymentStream, bookings: Sequence[Booking], confidence: float) -> RecurringSeries:
        return RecurringSeries(
            key=f"{stream.key_prefix}|0|{SeriesKey.discriminator(stream.mandate, None)}",
            counterparty=stream.counterparty, direction=stream.direction, interval_months=0,
            bookings=tuple(bookings), typical_cents=AmountLevels.level(bookings[-AmountLevels.RECENT:]),
            amount_kind="variable", annual_cents=sum(AmountLevels.cents(b) for b in self._last_year(bookings)),
            first_seen=bookings[0].booking_date, last_seen=bookings[-1].booking_date, next_expected=None,
            status="ended" if self._closed_on(bookings) else self._status(bookings).irregular(bookings[0].booking_date),
            confidence=confidence)

    def payments_last_year(self, bookings: Sequence[Booking]) -> int:
        return len(self._last_year(bookings))

    def _last_year(self, bookings: Sequence[Booking]) -> list[Booking]:
        horizon = self.horizon_of(bookings)
        return [b for b in bookings if 0 <= (horizon - b.booking_date).days < YEAR_DAYS]

    def _closed_on(self, bookings: Sequence[Booking]) -> dt.date | None:
        """the latest closing day if every account of the bookings is closed, else None"""
        accounts = {b.account_id for b in bookings}
        if not accounts or not accounts <= set(self.closed):
            return None
        return max(self.closed[a] for a in accounts)

    def _status(self, bookings: Sequence[Booking]) -> SeriesStatus:
        accounts = {b.account_id for b in bookings}
        start = min(self.start[a] for a in accounts)
        return SeriesStatus(self.horizon_of(bookings), start)
