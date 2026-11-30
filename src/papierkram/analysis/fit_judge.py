"""Decides whether a fit is a recurring series and how sure that is.

A fit needs the minimum number of payments of its interval and at least 60 % of its slots filled.
Fewer than four payments also need evidence beyond the dates: similar amounts (largest at most 1.2 times
the smallest) or one mandate that (nearly) no other booking of the stream in the span carries.
A fit of any amount (mode 'phase') must explain its stream: within its time span at most a quarter as
many other bookings of the stream as it has payments (at least one is allowed). An amount-led fit (mode
'level') must not change its amount often (AmountLevels.changes_often), may leave as few bookings at its
amounts in its span (unless they form a series of their own in another phase), and needs four payments
in a stream that is mostly other bookings (a shop with a subscription among purchases).
In a stream split by mandate, bookings that bear the stream's own mandate never count against a fit
that leaves them out (may_explain, phase_possible, judge): they are payments of the same contract, e.g. a
supplementary charge beside the yearly premium. Mandate-less bookings that joined the stream
(StreamSplitter) count as before; the evidence 'own mandate' still looks at all bookings.
Amounts that change often (variable, or a yearly premium that changes every year) are no evidence of
their own: the dates must be regular (regularity >= 0.6, 80 % of the slots filled) or the amounts stay
in a band (coefficient of variation at most 0.5, AmountLevels.band); with fewer than six payments both.

confidence = count factor * (0.4 + 0.6 * mean(coverage, date regularity, amount stability)), the count
factor rising from 0.5 at the minimum number of payments to 1 at full evidence: two yearly payments of
the same amount give 0.5."""
from __future__ import annotations

import bisect
from typing import Sequence

from .amount_levels import AmountLevels
from .booking import Booking
from .interval import Interval
from .period_fitter import PeriodFitter
from .phase_fit import PhaseFit
from .series_candidate import SeriesCandidate


class FitJudge:
    MIN_COVERAGE = 0.6
    SIMILAR_RATIO = 1.2
    STRONG_EVIDENCE = 4
    MIN_VARIABLE_STABILITY = 0.5           # coefficient of variation at most 0.5
    SHORT_VARIABLE = 6
    VARIABLE_REGULARITY = 0.6
    VARIABLE_COVERAGE = 0.8

    def __init__(self, pool: Sequence[Booking], mandate: str | None = None):
        self.pool = pool                       # oldest first
        self.mandate = mandate                 # the stream's mandate, if it was split by mandate
        self._days = [b.booking_date.toordinal() for b in pool]
        self._counted_days = [d for b, d in zip(pool, self._days) if self._counts(b)]

    def plausible(self, fit: PhaseFit) -> bool:
        """the cheap checks, made before double payments are looked for"""
        if fit.hits < fit.interval.min_payments or fit.coverage < self.MIN_COVERAGE:
            return False
        return fit.hits >= self.STRONG_EVIDENCE or self._similar(fit) or self._own_mandate(fit)

    def may_explain(self, fit: PhaseFit) -> bool:
        """False if a fit of any amount (mode 'phase') leaves too many other bookings in its span even
        when its double payments (at most as many as allowed) are taken out - checked before they are
        looked for"""
        if fit.mode != "phase":
            return True
        first, last = self._span(fit)
        in_span = bisect.bisect_right(self._counted_days, last) - bisect.bisect_left(self._counted_days, first)
        counted_hits = sum(1 for b in fit.primary_bookings if self._counts(b))
        return in_span - counted_hits - self._allowed(fit) <= self._allowed(fit)

    def phase_possible(self, interval: Interval) -> bool:
        """False if no fit of any amount at this interval can pass may_explain - from the dates alone,
        so that its seeds need not be fitted. A fit over s slots spans at least (s-1) periods of 28
        days per month plus the tolerance on both sides, reaches at most twice the tolerance beyond its
        first and last payment, and holds at least max(minimum payments, 60 % of s) and at most s plus
        twice the allowed other bookings of the stream; such a window must exist around consecutive
        bookings. Bookings of the stream's own mandate are free (they never count against a fit), so
        when the pool holds any, only the minimum number of payments is checked."""
        days, n = self._days, len(self._days)
        if n < interval.min_payments:
            return False
        if len(self._counted_days) < n:
            return True
        reach = 2 * interval.tolerance_days
        for slots in range(interval.min_payments, interval.max_slots(days[-1] - days[0]) + 1):
            least = max(interval.min_payments, next(h for h in range(slots + 1) if h / slots >= self.MIN_COVERAGE))
            most = slots + 2 * max(1, slots // 4)
            width = (slots - 1) * interval.MIN_MONTH_DAYS * interval.months + reach
            for i in range(n - least + 1):
                j = i + min(most, n - i)
                left = days[i] - reach if i == 0 else max(days[i - 1] + 1, days[i] - reach)
                right = days[j - 1] + reach if j == n else min(days[j] - 1, days[j - 1] + reach)
                if right - left >= width:
                    return True
        return False

    @staticmethod
    def score_bound(fit: PhaseFit) -> float:
        """the largest score (SeriesCandidate.rank[0]) the fit can reach: amount stability is at most 1"""
        return round(fit.hits * fit.coverage, 6)

    def judge(self, fit: PhaseFit) -> SeriesCandidate | None:
        if not self.plausible(fit):
            return None
        others = [b for b in self._others_in_span(fit) if self._counts(b)]
        allowed = self._allowed(fit)
        if fit.mode == "phase" and len(others) > allowed:
            return None
        levels = AmountLevels(fit.primary_bookings, fit.interval.months)
        if levels.changes_often and not self._variable_credible(fit, levels):
            return None
        if fit.mode == "level":
            if len(others) > fit.hits and fit.hits < self.STRONG_EVIDENCE or levels.changes_often:
                return None
            at_level = [b for b in others if self._at_level(b, fit)]
            if len(at_level) > allowed and len(at_level) - self._second_series(fit, at_level) > allowed:
                return None
        return SeriesCandidate(fit, levels, self._confidence(fit, levels))

    @staticmethod
    def _confidence(fit: PhaseFit, levels: AmountLevels) -> float:
        interval = fit.interval
        evidence = (fit.hits - interval.min_payments) / (interval.full_evidence - interval.min_payments)
        count = 0.5 + 0.5 * min(1.0, evidence)
        quality = (fit.coverage + fit.regularity + levels.stability) / 3
        return round(count * (0.4 + 0.6 * quality), 3)

    def _similar(self, fit: PhaseFit) -> bool:
        cents = [AmountLevels.cents(b) for b in fit.primary_bookings]
        return max(cents) <= self.SIMILAR_RATIO * min(cents)

    def _variable_credible(self, fit: PhaseFit, levels: AmountLevels) -> bool:
        """amounts that differ all the time are no evidence of their own: the dates must be regular
        (a credit card bill) or the amounts stay in a band - and both for a short series"""
        regular = fit.regularity >= self.VARIABLE_REGULARITY and fit.coverage >= self.VARIABLE_COVERAGE
        banded = levels.band >= self.MIN_VARIABLE_STABILITY
        if fit.hits >= self.SHORT_VARIABLE:
            return regular or banded
        return regular and banded

    def _counts(self, booking: Booking) -> bool:
        """whether the booking counts against a fit that leaves it out: all but those of the stream's own mandate"""
        return not booking.carries(self.mandate)

    @staticmethod
    def _allowed(fit: PhaseFit) -> int:
        """other bookings a fit may leave in its span"""
        return max(1, fit.hits // 4)

    def _own_mandate(self, fit: PhaseFit) -> bool:
        mandates = {b.mandate_reference for b in fit.primary_bookings}
        if len(mandates) != 1 or None in mandates:
            return False
        sharing = sum(1 for b in self._others_in_span(fit) if b.mandate_reference in mandates)
        return sharing <= self._allowed(fit)

    @staticmethod
    def _second_series(fit: PhaseFit, bookings: list[Booking]) -> int:
        """how many of the bookings form a series of the same interval in another phase (a second
        subscription of the same price)"""
        segments = PeriodFitter(fit.interval).fit(bookings, bookings[0], bookings, "level")
        hits = max((s.hits for s in segments), default=0)
        return hits if hits >= fit.interval.min_payments else 0

    @staticmethod
    def _at_level(booking: Booking, fit: PhaseFit) -> bool:
        cents = AmountLevels.cents(booking)
        return any(AmountLevels.close(cents, AmountLevels.cents(b)) for b in fit.primary_bookings)

    def _others_in_span(self, fit: PhaseFit) -> list[Booking]:
        """bookings of the stream inside the fit's time span that are not part of it (all of them, also
        those of the stream's own mandate)"""
        first, last = self._span(fit)
        members = {b.id for b in fit.members}
        lo, hi = bisect.bisect_left(self._days, first), bisect.bisect_right(self._days, last)
        return [b for b in self.pool[lo:hi] if b.id not in members]

    @staticmethod
    def _span(fit: PhaseFit) -> tuple[int, int]:
        """first and last day (ordinals) of the fit's time span: its slots and their tolerance"""
        tolerance = fit.interval.tolerance_days
        return (fit.slot_date(fit.first_slot).toordinal() - tolerance,
                fit.slot_date(fit.last_slot).toordinal() + tolerance)
