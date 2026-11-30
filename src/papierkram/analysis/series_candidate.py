"""A fit that FitJudge accepted, with its amount profile, confidence and rank among the candidates."""
from __future__ import annotations

from dataclasses import dataclass

from .amount_levels import AmountLevels
from .phase_fit import PhaseFit


@dataclass(frozen=True)
class SeriesCandidate:
    fit: PhaseFit
    levels: AmountLevels
    confidence: float

    MIN_WEIGHT = 0.05

    @property
    def rank(self) -> tuple:
        """larger is better: covered payments weighted by the share of filled slots and the amount
        stability (a yearly premium beats a half-yearly fit that also catches a supplementary charge or
        a second contract); the rest only makes the choice deterministic"""
        fit = self.fit
        score = fit.hits * fit.coverage * max(self.levels.stability, self.MIN_WEIGHT)
        return (round(score, 6), fit.hits, round(fit.regularity, 6), -fit.interval.months,
                -fit.primaries[0][1].booking_date.toordinal(), fit.mode == "phase", -fit.anchor.toordinal())
