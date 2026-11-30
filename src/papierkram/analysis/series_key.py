"""The stable key of a series: '<counterparty key>|<direction>|<interval months>|<discriminator>'.

The discriminator rests on the first payment of the series only, so payments added at the end do not
change it:
  m:<mandate>    the counterparty's bookings were split by SEPA mandate
  irr            irregular habitual stream (interval 0)
  a<cents>       otherwise: the amount of the first payment (a phase bucket was rejected: salaries and
                 month-end debits wander across any day boundary, so the key would flip)
Two series of one stream with the same key (e.g. two subscriptions of the same price) get the phase of
the first payment appended: '-dNN' for monthly series - d01 (days 27..5, turn of the month), d11
(6..15), d21 (16..26) - and '-mNN' for longer intervals, the first calendar month of the phase
(quarterly in Jan/Apr/Jul/Oct = m01), both taken five days after the payment so a payment due at a
month's end belongs to the following month; as a last resort '-b<id of the first booking>'."""
from __future__ import annotations

import dataclasses
import datetime as dt
from collections import Counter

from .booking import Booking
from .recurring_series import RecurringSeries


class SeriesKey:
    TURN_OF_MONTH_SHIFT = 5

    @staticmethod
    def discriminator(mandate: str | None, first: Booking | None) -> str:
        if mandate:
            return f"m:{mandate}"
        if first is None:
            return "irr"
        return f"a{abs(first.amount_cents)}"

    @classmethod
    def phase(cls, months: int, day: dt.date) -> str:
        shifted = day + dt.timedelta(days=cls.TURN_OF_MONTH_SHIFT)
        if months == 1:
            return f"d{(min(shifted.day, 30) - 1) // 10 * 10 + 1:02d}"
        return f"m{(shifted.month - 1) % max(months, 1) + 1:02d}"

    @classmethod
    def unique(cls, series: list[RecurringSeries]) -> list[RecurringSeries]:
        for suffix in (lambda s: f"-{cls.phase(s.interval_months, s.first_seen)}", lambda s: f"-b{s.bookings[0].id}"):
            counts = Counter(s.key for s in series)
            series = [dataclasses.replace(s, key=s.key + suffix(s)) if counts[s.key] > 1 else s for s in series]
        if len({s.key for s in series}) != len(series):
            raise ValueError(f"Serienschlüssel nicht eindeutig: {sorted(s.key for s in series)}")
        return series
