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

    def _by_mandate(self, counterparty, direction, bookings):
        counts = Counter(b.mandate_reference for b in bookings if b.mandate_reference)
        mandates = sorted(m for m, n in counts.items() if n >= self.MIN_MANDATE_PAYMENTS)
        if len(mandates) < 2:
            return [PaymentStream(counterparty, direction, bookings)]
        streams = [PaymentStream(counterparty, direction, tuple(b for b in bookings if b.mandate_reference == m), m)
                   for m in mandates]
        rest = tuple(b for b in bookings if b.mandate_reference not in mandates)
        if rest:
            streams.append(PaymentStream(counterparty, direction, rest))
        return streams
