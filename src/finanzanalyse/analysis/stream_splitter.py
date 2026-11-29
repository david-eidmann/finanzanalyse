"""Cuts the bookings into payment streams: per counterparty key and direction, zero amounts dropped.

A stream whose counterparty uses several mandates with at least two payments each is split per mandate;
the rest (no mandate or a mandate seen once) stays one stream. With at most one such mandate nothing is
split. The result does not depend on the order of the input.

A missing mandate means "unknown", not "another contract": older bank exports and PDF statements carry
none. So in a split, a mandate-less booking dated before the first mandate-bearing booking of the
counterparty (in this direction) joins the mandate stream it continues, when that is unambiguous:
  1. phase: the booking fits a mandate stream when it lies within the tolerance of a slot of the
     stream's own rhythm anchored on any of its payments. The rhythm is the Interval whose period is
     nearest to the median gap between the stream's consecutive payments (a yearly premium plus the odd
     supplementary charge reads as half-yearly, which still keeps the day-of-year phase).
  2. one stream fits: it joins that stream, whatever the amount (premiums rise over the years).
  3. several fit: it joins the one with the nearest amount level (smallest ratio to one of its
     payments) if the runner-up is more than FitJudge.SIMILAR_RATIO times farther; else it stays in the
     rest, as does a booking no stream fits.
Mandate-less bookings among mandate-bearing times stay in the rest. The streams keep their mandate,
so the series key discriminator 'm:<mandate>' does not change."""
from __future__ import annotations

import math
import statistics
from collections import Counter
from typing import Iterable

from .booking import Booking
from .counterparty import Counterparty
from .fit_judge import FitJudge
from .interval import AVERAGE_MONTH_DAYS, Interval
from .payment_stream import PaymentStream


class StreamSplitter:
    MIN_MANDATE_PAYMENTS = 2

    def split(self, entries: Iterable[tuple[Booking, Counterparty]]) -> list[PaymentStream]:
        groups: dict[tuple[str, str], list[tuple[Booking, Counterparty]]] = {}
        for booking, counterparty in entries:
            if booking.amount_cents == 0:
                continue
            direction = "debit" if booking.is_debit else "credit"
            groups.setdefault((counterparty.key, direction), []).append((booking, counterparty))
        streams = []
        for (_, direction), items in sorted(groups.items()):
            items.sort(key=lambda item: (item[0].booking_date, item[0].id))
            counterparty = items[-1][1]
            streams.extend(self._by_mandate(counterparty, direction, tuple(b for b, _ in items)))
        return streams

    def _by_mandate(self, counterparty: Counterparty, direction: str, bookings: tuple[Booking, ...]) -> list[PaymentStream]:
        counts = Counter(b.mandate_reference for b in bookings if b.mandate_reference)
        mandates = sorted(m for m, n in counts.items() if n >= self.MIN_MANDATE_PAYMENTS)
        if len(mandates) < 2:
            return [PaymentStream(counterparty, direction, bookings)]
        anchors = {m: tuple(b for b in bookings if b.carries(m)) for m in mandates}
        members = {m: list(payments) for m, payments in anchors.items()}
        first_mandated = min(b.booking_date for b in bookings if b.mandate_reference)
        rest = []
        for booking in bookings:
            if booking.mandate_reference in members:
                continue
            home = None
            if not booking.mandate_reference and booking.booking_date < first_mandated:
                home = self._home(booking, anchors)
            (rest if home is None else members[home]).append(booking)
        order = lambda b: (b.booking_date, b.id)
        streams = [PaymentStream(counterparty, direction, tuple(sorted(members[m], key=order)), m) for m in mandates]
        if rest:
            streams.append(PaymentStream(counterparty, direction, tuple(rest)))
        return streams

    def _home(self, booking: Booking, anchors: dict[str, tuple[Booking, ...]]) -> str | None:
        """the mandate whose own payments (without joined ones) the mandate-less booking clearly continues, or None"""
        fits = sorted((self._amount_distance(booking, payments), mandate) for mandate, payments in anchors.items()
                      if self._in_phase(booking, payments))
        if len(fits) == 1 or (fits and fits[1][0] > FitJudge.SIMILAR_RATIO * fits[0][0]):
            return fits[0][1]
        return None

    @classmethod
    def _in_phase(cls, booking: Booking, payments: tuple[Booking, ...]) -> bool:
        interval = cls._rhythm(payments)
        return any(abs(interval.nearest_slot(p.booking_date, booking.booking_date)[1]) <= interval.tolerance_days
                   for p in payments)

    @staticmethod
    def _rhythm(payments: tuple[Booking, ...]) -> Interval:
        """the Interval nearest to the median gap between consecutive payments (at least two)"""
        days = sorted(p.booking_date.toordinal() for p in payments)
        gap = max(1, statistics.median_low(b - a for a, b in zip(days, days[1:])))
        return min(Interval.all(), key=lambda i: (abs(math.log(gap / (i.months * AVERAGE_MONTH_DAYS))), i.months))

    @staticmethod
    def _amount_distance(booking: Booking, payments: tuple[Booking, ...]) -> float:
        cents = abs(booking.amount_cents)
        return min(max(cents, abs(p.amount_cents)) / min(cents, abs(p.amount_cents)) for p in payments)
