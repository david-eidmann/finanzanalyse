"""The numbers of one TraitMeasure (ArchiveStatistics.traits): the papers of its base and per segment the papers
in it - the same SQL as PaperFilter.trait, so a count equals the list behind it."""
from __future__ import annotations

from dataclasses import dataclass

from .trait_measure import TraitMeasure
from .trait_segment import TraitSegment


@dataclass(frozen=True)
class TraitCount:
    measure: TraitMeasure
    base: int
    segments: tuple[tuple[TraitSegment, int], ...]
