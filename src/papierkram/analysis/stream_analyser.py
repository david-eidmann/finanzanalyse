"""Finds the series of one payment stream, greedily: of all fits (every interval, every distinct phase
of the remaining bookings as seed, amount-agnostic and amount-led) FitJudge accepts, the best-ranked
becomes a series and its bookings leave the pool; repeated until nothing is accepted. In a stream split by
mandate the judge knows the mandate: its bookings never count against a fit. What remains is
an irregular habitual series if it holds at least six payments in the last year before the horizon,
otherwise it stays out (one-off purchases)."""
from __future__ import annotations

from typing import Iterator, Sequence

from .amount_levels import AmountLevels
from .booking import Booking
from .fit_judge import FitJudge
from .interval import Interval
from .payment_stream import PaymentStream
from .period_fitter import PeriodFitter
from .recurring_series import RecurringSeries
from .series_builder import SeriesBuilder
from .series_candidate import SeriesCandidate
from .series_key import SeriesKey


class StreamAnalyser:
    MIN_HABITUAL = 6
    HABITUAL_FULL = 24

    def __init__(self, builder: SeriesBuilder):
        self.builder = builder

    def series(self, stream: PaymentStream) -> list[RecurringSeries]:
        pool = list(stream.bookings)
        found = []
        while (best := self._best(pool, stream.mandate)) is not None:
            found.append(self.builder.periodic(stream, best))
            used = {b.id for b in best.fit.members}
            pool = [b for b in pool if b.id not in used]
        if pool and (count := self.builder.payments_last_year(pool)) >= self.MIN_HABITUAL:
            confidence = 0.5 + 0.5 * min(1.0, (count - self.MIN_HABITUAL) / (self.HABITUAL_FULL - self.MIN_HABITUAL))
            found.append(self.builder.irregular(stream, pool, round(confidence, 3)))
        return SeriesKey.unique(found)

    def _best(self, pool: Sequence[Booking], mandate: str | None) -> SeriesCandidate | None:
        judge = FitJudge(pool, mandate)
        at_level = self._at_level(pool)
        best = None
        for interval in Interval.all():
            if best is not None and interval.max_slots((pool[-1].booking_date - pool[0].booking_date).days) < best.rank[0]:
                continue                        # too few slots to beat the best: score <= hits <= slots
            fitter = PeriodFitter(interval)
            settled = set()
            phase = judge.phase_possible(interval)
            for anchor, candidates, mode in self._seeds(pool, interval, at_level, phase):
                start, primaries = fitter.settle(candidates, anchor.booking_date, mode)
                if (id(candidates), start, mode) in settled:
                    continue                    # same anchor after refinement: the same fits again
                settled.add((id(candidates), start, mode))
                for fit in fitter.segment_fits(pool, start, primaries, mode):
                    if best is not None and judge.score_bound(fit) < best.rank[0]:
                        continue
                    if not judge.plausible(fit) or not judge.may_explain(fit):
                        continue
                    candidate = judge.judge(fitter.with_doubles(fit, pool))
                    if candidate is not None and (best is None or candidate.rank > best.rank):
                        best = candidate
        return best

    @staticmethod
    def _at_level(pool: Sequence[Booking]) -> dict[int, list[Booking]]:
        """per amount of the pool the bookings at that amount (AmountLevels.close), oldest first. The
        amounts close to one form a contiguous range of the sorted amounts: below it closeness is
        measured against the one, above it against the larger amount, both monotone."""
        positions: dict[int, list[int]] = {}
        for i, b in enumerate(pool):
            positions.setdefault(AmountLevels.cents(b), []).append(i)
        values = sorted(positions)
        at_level: dict[int, list[Booking]] = {}
        shared: dict[tuple[int, int], list[Booking]] = {}   # one list per range: fits are remembered per list
        for at, cents in enumerate(values):
            lo, hi = StreamAnalyser._edge(values, cents, at, -1), StreamAnalyser._edge(values, cents, at, 1)
            if (lo, hi) not in shared:
                shared[(lo, hi)] = [pool[i] for i in sorted(i for v in values[lo:hi + 1] for i in positions[v])]
            at_level[cents] = shared[(lo, hi)]
        return at_level

    @staticmethod
    def _edge(values: list[int], cents: int, at: int, step: int) -> int:
        """the farthest index from 'at' in direction step whose amount is still close to cents"""
        inside, outside = at, (-1 if step < 0 else len(values))
        while abs(outside - inside) > 1:
            middle = (inside + outside) // 2
            if AmountLevels.close(values[middle], cents):
                inside = middle
            else:
                outside = middle
        return inside

    @staticmethod
    def _seeds(pool: Sequence[Booking], interval: Interval, at_level: dict[int, list[Booking]], phase: bool
               ) -> Iterator[tuple[Booking, Sequence[Booking], str]]:
        """(anchor, candidate bookings, mode): one seed per distinct phase over the whole pool (unless
        no fit of any amount can explain the stream: phase False), and per distinct phase and amount
        over the bookings at that amount if there are at least two"""
        seen = set()
        for b in pool if phase else ():
            day = b.booking_date
            phase = ((day.year * 12 + day.month) % interval.months, day.day)
            if phase not in seen:
                seen.add(phase)
                yield b, pool, "phase"
        for b in pool:
            day = b.booking_date
            key = ((day.year * 12 + day.month) % interval.months, day.day, AmountLevels.cents(b))
            if key not in seen and len(at_level[key[2]]) >= 2:
                seen.add(key)
                yield b, at_level[key[2]], "level"
