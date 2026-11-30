"""Fits the bookings of a stream against one interval and phase.

The phase is an anchor date; slot k is expected at anchor + k periods (day clamped to the month's end),
so date jitter does not accumulate. Each booking goes to its nearest slot if it lies within the
tolerance; per slot one primary payment is chosen (the nearest; in mode 'phase' also the closest in
amount to the payments that are alone in their slot); the anchor is moved by the median or mid-range
offset of the primaries while that keeps more payments or brings them closer. Gaps of more missing slots than the interval allows cut the fit into
segments. Extra payments of the primary's amount in a filled period slot become double payments
(only a few - a second payment in most slots is a second series, not a double)."""
from __future__ import annotations

import bisect
import datetime as dt
import statistics
from typing import Sequence

from .amount_levels import AmountLevels
from .booking import Booking
from .interval import Interval
from .phase_fit import PhaseFit


class PeriodFitter:
    REFINE_ROUNDS = 4
    SPARSE_FACTOR = 3        # fewer bookings than a third of the slots: look up each booking's slot alone
    MIN_STEP_RATIO = 0.25

    def __init__(self, interval: Interval):
        self.interval = interval
        # remembered per list (held in the value, so that its id stays unique while remembered), anchor ...
        self._known: dict[tuple[int, dt.date, str], tuple[Sequence[Booking], list[tuple[int, Booking, int]]]] = {}
        self._days: dict[int, tuple[Sequence[Booking], list[int]]] = {}
        self._assigned: dict[tuple[int, dt.date, bool], tuple[Sequence[Booking], dict]] = {}

    def fit(self, pool: Sequence[Booking], anchor: Booking, candidates: Sequence[Booking], mode: str) -> list[PhaseFit]:
        """the segments (without double payments) of the fit seeded by 'anchor' over 'candidates' (all
        of the pool, oldest first, in mode 'phase'; only those at the anchor's amount in mode 'level',
        which then follows lasting changes of level through the pool)"""
        start, primaries = self.settle(candidates, anchor.booking_date, mode)
        return self.segment_fits(pool, start, primaries, mode)

    def settle(self, candidates: Sequence[Booking], start: dt.date, mode: str
               ) -> tuple[dt.date, list[tuple[int, Booking, int]]]:
        """the anchor after refinement and its primaries: everything after this depends on them alone,
        so seeds that settle on the same anchor give the same fit"""
        primaries = self._primaries(candidates, start, mode)
        for _ in range(self.REFINE_ROUNDS):
            moved, moved_primaries = self._refined(candidates, start, primaries, mode)
            if moved == start:
                break
            start, primaries = moved, moved_primaries
        return start, primaries

    def segment_fits(self, pool: Sequence[Booking], start: dt.date, primaries: list[tuple[int, Booking, int]],
                     mode: str) -> list[PhaseFit]:
        fits = []
        for segment in self._segments(primaries):
            fit = PhaseFit(self.interval, start, tuple(segment), mode=mode)
            if mode == "level" and fit.hits >= 2:
                fit = self._follow_levels(fit, pool)
            fits.append(fit)
        return fits

    def _refined(self, candidates: Sequence[Booking], start: dt.date, primaries: list[tuple[int, Booking, int]],
                 mode: str) -> tuple[dt.date, list[tuple[int, Booking, int]]]:
        """the anchor moved by the median or the mid-range of the offsets, whichever keeps more
        payments (then the smaller total offset); unmoved if neither is better"""
        offsets = [offset for _, _, offset in primaries]
        best = (start, primaries)

        def quality(found: list[tuple[int, Booking, int]]) -> tuple[int, int]:
            return len(found), -sum(abs(offset) for _, _, offset in found)

        for shift in (round(statistics.median(offsets)), round((min(offsets) + max(offsets)) / 2)):
            moved = start + dt.timedelta(days=shift)
            found = self._primaries(candidates, moved, mode) if shift else primaries
            if quality(found) > quality(best[1]):
                best = (moved, found)
        return best

    def _assign(self, bookings: Sequence[Booking], start: dt.date, within_tolerance: bool = True
                ) -> dict[int, list[tuple[Booking, int]]]:
        """bookings (oldest first) by nearest slot, with their offset in days; remembered, read-only.
        The nearest slot of a booking does not depend on the others: the slots of a part of the list
        are those of the whole list without the other bookings (see _assign_part)"""
        key = (id(bookings), start, within_tolerance)
        if key not in self._assigned:
            self._assigned[key] = (bookings, self._nearest_slots(bookings, start, within_tolerance))
        return self._assigned[key][1]

    def _assign_part(self, bookings: Sequence[Booking], start: dt.date, left_out: set[int],
                     within_tolerance: bool = True) -> dict[int, list[tuple[Booking, int]]]:
        """_assign of the bookings without those whose id is in 'left_out'"""
        slots = {}
        for k, items in self._assign(bookings, start, within_tolerance).items():
            kept = [item for item in items if item[0].id not in left_out]
            if kept:
                slots[k] = kept
        return slots

    def _nearest_slots(self, bookings: Sequence[Booking], start: dt.date, within_tolerance: bool
                       ) -> dict[int, list[tuple[Booking, int]]]:
        slots: dict[int, list[tuple[Booking, int]]] = {}
        if not bookings:
            return slots
        first, last = bookings[0].booking_date, bookings[-1].booking_date
        if len(bookings) * self.SPARSE_FACTOR < (last - first).days // (Interval.MIN_MONTH_DAYS * self.interval.months):
            return self._nearest_slots_sparse(bookings, start, within_tolerance)
        k_first, table = self.interval.slot_table(start, first, last)
        tolerance = self.interval.tolerance_days
        days = self._ordinals(bookings)
        if within_tolerance:                    # per slot: the tolerance is below half the shortest period
            for i, expected in enumerate(table):
                lo, hi = bisect.bisect_left(days, expected - tolerance), bisect.bisect_right(days, expected + tolerance)
                if lo < hi:
                    slots[k_first + i] = [(bookings[j], days[j] - expected) for j in range(lo, hi)]
            return slots
        last = len(table) - 1
        i = 0
        for b, day in zip(bookings, days):      # oldest first: the nearest slot never moves back
            while i < last and table[i + 1] - day < day - table[i]:
                i += 1
            offset = day - table[i]
            if not within_tolerance or abs(offset) <= tolerance:
                slots.setdefault(k_first + i, []).append((b, offset))
        return slots

    def _nearest_slots_sparse(self, bookings: Sequence[Booking], start: dt.date, within_tolerance: bool
                              ) -> dict[int, list[tuple[Booking, int]]]:
        """_nearest_slots for few bookings over a long time: per booking instead of a table of every slot"""
        slots: dict[int, list[tuple[Booking, int]]] = {}
        tolerance = self.interval.tolerance_days
        for b in bookings:
            k, offset = self.interval.nearest_slot(start, b.booking_date)
            if not within_tolerance or abs(offset) <= tolerance:
                slots.setdefault(k, []).append((b, offset))
        return slots

    def _primaries(self, bookings: Sequence[Booking], start: dt.date, mode: str) -> list[tuple[int, Booking, int]]:
        """per filled slot the primary payment; remembered per candidate list (held, so that its id
        stays unique), anchor and mode - many seeds pass through the same anchors while refining"""
        key = (id(bookings), start, mode)
        if key not in self._known:
            self._known[key] = (bookings, self._chosen(bookings, start, mode))
        return self._known[key][1]

    def _chosen(self, bookings: Sequence[Booking], start: dt.date, mode: str) -> list[tuple[int, Booking, int]]:
        slots = self._assign(bookings, start)
        if all(len(c) == 1 for c in slots.values()):
            return [(k, *slots[k][0]) for k in sorted(slots)]
        single = [AmountLevels.cents(c[0][0]) for c in slots.values() if len(c) == 1]
        reference = statistics.median(single or [AmountLevels.cents(b) for c in slots.values() for b, _ in c])
        tolerance = self.interval.tolerance_days

        def cost(item: tuple[Booking, int]) -> tuple:
            b, offset = item
            deviation = 0.0 if mode == "level" else min(1.0, abs(AmountLevels.cents(b) - reference) / reference)
            return abs(offset) / tolerance + 2 * deviation, b.booking_date, b.id

        return [(k, *(slots[k][0] if len(slots[k]) == 1 else min(slots[k], key=cost))) for k in sorted(slots)]

    def _segments(self, primaries: list[tuple[int, Booking, int]]) -> list[list[tuple[int, Booking, int]]]:
        segments: list[list[tuple[int, Booking, int]]] = []
        for item in primaries:
            if segments and item[0] - segments[-1][-1][0] - 1 <= self.interval.max_gap:
                segments[-1].append(item)
            else:
                segments.append([item])
        return segments

    def _follow_levels(self, fit: PhaseFit, pool: Sequence[Booking]) -> PhaseFit:
        """extend a level fit by runs of at least two payments at another level (at most four times or a
        quarter of the old one) in the slots before its first and after its last payment: price steps of a
        series inside a mixed stream. Only slots with a single candidate count, so that random
        purchases do not chain up."""
        primaries = list(fit.primaries)
        for step in (1, -1):
            while True:
                used = {b.id for _, b, _ in primaries}
                edge = primaries[-1] if step == 1 else primaries[0]
                run = self._run(lambda k: self._single(pool, fit.anchor, k, used), edge, step)
                if len(run) < 2:
                    break
                ratio = AmountLevels.level([b for _, b, _ in run]) / AmountLevels.cents(edge[1])
                if not self.MIN_STEP_RATIO <= ratio <= 1 / self.MIN_STEP_RATIO:
                    break
                primaries = sorted(primaries + run, key=lambda item: item[0])
        return PhaseFit(fit.interval, fit.anchor, tuple(primaries), mode=fit.mode)

    def _single(self, pool: Sequence[Booking], start: dt.date, k: int, used: set[int]) -> tuple[Booking, int] | None:
        """the only booking of the pool outside 'used' within the tolerance of slot k (with its offset),
        None if there is none or more than one. The tolerance is below half the shortest period, so
        such a booking has slot k as its nearest slot (as in _assign)."""
        days = self._ordinals(pool)
        expected = self.interval.slot_date(start, k).toordinal()
        tolerance = self.interval.tolerance_days
        lo, hi = bisect.bisect_left(days, expected - tolerance), bisect.bisect_right(days, expected + tolerance)
        found = [b for b in pool[lo:hi] if b.id not in used]
        return (found[0], found[0].booking_date.toordinal() - expected) if len(found) == 1 else None

    def _ordinals(self, bookings: Sequence[Booking]) -> list[int]:
        """the booking days as ordinals, remembered per list (oldest first)"""
        key = id(bookings)
        if key not in self._days:
            self._days[key] = (bookings, [b.booking_date.toordinal() for b in bookings])
        return self._days[key][1]

    def _run(self, single, edge: tuple[int, Booking, int], step: int) -> list[tuple[int, Booking, int]]:
        """the payments at one level in consecutive slots (gaps as the interval allows) beyond 'edge';
        single(k): the only candidate (booking, offset) of slot k or None"""
        run: list[tuple[int, Booking, int]] = []
        k, gap = edge[0] + step, 0
        while gap <= self.interval.max_gap:
            found = single(k)
            if found and (not run or AmountLevels.close(AmountLevels.cents(found[0]),
                                                       AmountLevels.level([b for _, b, _ in run]))):
                run.append((k, *found))
                gap = 0
            elif found and len(run) == 1:
                run = [(k, *found)]             # the first was a transition (pro-rata) payment
                gap = 0
            else:
                gap += 1
            k += step
        return run

    def with_doubles(self, fit: PhaseFit, pool: Sequence[Booking]) -> PhaseFit:
        """the fit with the extra payments of a primary's amount in its period slot"""
        used = {b.id for b in fit.primary_bookings}
        by_slot = {k: b for k, b, _ in fit.primaries}
        doubles = []
        slots = self._assign_part(pool, fit.anchor, used, within_tolerance=False)
        for k, items in sorted(slots.items()):
            primary = by_slot.get(k)
            for b, _ in items:
                if primary is not None and AmountLevels.close(AmountLevels.cents(b), AmountLevels.cents(primary)):
                    doubles.append((primary, b))
        if not doubles or len(doubles) > max(1, fit.hits // 4):
            return fit
        return PhaseFit(fit.interval, fit.anchor, fit.primaries, tuple(doubles), fit.mode)
