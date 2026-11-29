"""How the amount of a periodic series behaves: one level (fixed), a few lasting levels (stepped) or
an amount that differs most of the time (variable).

The payments (one per slot, oldest first) are cut into runs of nearly equal amounts. A level must hold
for at least two payments unless it is the latest; for half-yearly and yearly series one payment is
enough (it held for half a year or a year). A series may have at most a third as many levels as
payments (at least two); a half-yearly or yearly one any number as long as no earlier level comes back,
so a yearly premium that changes every year is stepped, while two amounts taking turns are variable.
Such a series with more levels than a third of its payments changes_often: it keeps its levels and
price steps, but like a variable one its amounts are no evidence of their own (FitJudge) and its
stability is the band of its amounts. With that minimum of two, a single payment is an outlier
and neither a level nor a step when it lies between two runs of the same level (one-off extra charge),
between two different levels (transition, e.g. a pro-rata payment at the change) or before the first
lasting level (pro-rata start); at most one outlier per six payments. The tight pass (2.5 %) finds
price changes of subscriptions and contracts. If it fails, a coarse pass (15 %) accepts up to three
long phases that differ by more than 30 % - e.g. interest-only payments of a loan whose amount wanders
a little, then the full instalment. Otherwise the series is variable."""
from __future__ import annotations

import statistics
from typing import Sequence

from .booking import Booking
from .price_step import PriceStep


class AmountLevels:
    TIGHT = 0.025
    TIGHT_MIN_CENTS = 5
    COARSE = 0.15
    COARSE_JUMP = 0.3
    COARSE_MAX_RUNS = 3
    COARSE_MIN_RUN = 3
    RECENT = 6
    LONG_INTERVAL_MONTHS = 6

    def __init__(self, payments: Sequence[Booking], interval_months: int):
        if not payments:
            raise ValueError(f"AmountLevels ohne Zahlungen (Intervall {interval_months})")
        self.payments = tuple(payments)
        self.min_run = 1 if interval_months >= self.LONG_INTERVAL_MONTHS else 2
        self.kind, self.runs, self.outliers, self._coarse = self._classify()

    @classmethod
    def close(cls, a: int, b: int, tolerance: float | None = None) -> bool:
        """two positive amounts on the same level"""
        tolerance = cls.TIGHT if tolerance is None else tolerance
        return abs(a - b) <= max(tolerance * max(a, b), cls.TIGHT_MIN_CENTS)

    @staticmethod
    def cents(booking: Booking) -> int:
        return abs(booking.amount_cents)

    @classmethod
    def level(cls, run: Sequence[Booking]) -> int:
        return round(statistics.median(cls.cents(b) for b in run))

    @property
    def typical_cents(self) -> int:
        """current amount per payment: the latest level, for variable amounts the median of the last six"""
        latest = self.runs[-1] if self.kind != "variable" else self.payments
        return self.level(latest[-self.RECENT:])

    @property
    def stability(self) -> float:
        """1 = constant amount; for amounts that change often (variable or not) the band"""
        if self.kind == "fixed":
            return 1.0
        if self.kind == "stepped" and not self.changes_often:
            return 0.75 if self._coarse else 0.9
        return self.band

    @property
    def band(self) -> float:
        """1 - coefficient of variation of the amounts of the last year, whatever the kind"""
        recent = [self.cents(b) for b in self.payments[-12:]]
        mean = statistics.fmean(recent)
        return max(0.0, 1.0 - statistics.pstdev(recent) / mean)

    @property
    def changes_often(self) -> bool:
        """variable, or stepped (tight) with more levels than a third of the payments - possible only for
        half-yearly and yearly series, e.g. a premium that changes every year"""
        return self.kind == "variable" or (not self._coarse and len(self.runs) > self._max_runs())

    def price_steps(self, began_with_data: bool) -> tuple[PriceStep, ...]:
        """one step per change of level; how long the first level held is unknown if the series may
        have begun before the data does"""
        steps = []
        for i in range(1, len(self.runs)):
            old, new = self.runs[i - 1], self.runs[i]
            held: int | None = (new[0].booking_date - old[0].booking_date).days
            if i == 1 and began_with_data:
                held = None
            steps.append(PriceStep(new[0].booking_date, new[0].id, self.level(old), self.level(new), held))
        return tuple(steps)

    def _classify(self):
        n = len(self.payments)
        allowed_outliers = max(1, n // 6)
        runs, outliers = self._runs(self.TIGHT)
        few_runs = len(runs) <= self._max_runs() or (self.min_run == 1 and not self._level_returns(runs))
        if (len(outliers) <= allowed_outliers and few_runs
                and all(len(r) >= self.min_run for r in runs[:-1])):
            return ("fixed" if len(runs) == 1 else "stepped"), runs, outliers, False
        runs, outliers = self._runs(self.COARSE)
        if (2 <= len(runs) <= self.COARSE_MAX_RUNS and len(outliers) <= allowed_outliers
                and all(len(r) >= self.COARSE_MIN_RUN for r in runs[:-1]) and len(runs[-1]) >= 2
                and all(not self.close(self.level(a), self.level(b), self.COARSE_JUMP) for a, b in zip(runs, runs[1:]))):
            return "stepped", runs, outliers, True
        return "variable", (self.payments,), frozenset(), False

    def _level_returns(self, runs: Sequence[Sequence[Booking]]) -> bool:
        """whether a level comes back after another one (adjacent runs are never close)"""
        levels = [self.level(r) for r in runs]
        return any(self.close(levels[i], levels[j]) for j in range(len(levels)) for i in range(j - 1))

    def _max_runs(self) -> int:
        """the most levels a series with lasting levels of at least two payments may have"""
        return max(2, len(self.payments) // 3)

    def _runs(self, tolerance: float) -> tuple[tuple[tuple[Booking, ...], ...], frozenset[int]]:
        runs: list[list[Booking]] = []
        for b in self.payments:
            if runs and self.close(self.cents(b), self.level(runs[-1]), tolerance):
                runs[-1].append(b)
            else:
                runs.append([b])
        outliers: set[int] = set()
        while self.min_run > 1 and (found := self._outlier(runs, tolerance)) is not None:
            i, merge = found
            outliers.add(runs[i][0].id)
            if merge:
                runs[i - 1:i + 2] = [runs[i - 1] + runs[i + 1]]
            else:
                del runs[i]
        return tuple(tuple(r) for r in runs), frozenset(outliers)

    def _outlier(self, runs: list[list[Booking]], tolerance: float) -> tuple[int, bool] | None:
        """(index of the first single-payment run that is an outlier, whether its neighbours merge)"""
        for i, run in enumerate(runs):
            if len(run) != 1 or len(runs) == 1:
                continue
            if i == 0:
                if len(runs[1]) >= 2:
                    return i, False
                continue
            if i == len(runs) - 1:
                continue
            before, after = self.level(runs[i - 1]), self.level(runs[i + 1])
            if self.close(before, after, tolerance):
                return i, True
            if min(before, after) < self.cents(run[0]) < max(before, after) and len(runs[i + 1]) >= 2:
                return i, False
        return None
