"""Papers of one kategorie/unterkategorie pair (ArchiveStatistics.by_category): counted per paper by its main
document, "" = none; weight = the sum of their wichtigkeit (a paper without one counts 0)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CategoryCount:
    category: str
    subcategory: str
    count: int
    weight: int
