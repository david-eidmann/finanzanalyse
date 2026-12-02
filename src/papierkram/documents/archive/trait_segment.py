"""One value of a TraitMeasure (PaperTraits): its key (the part after ':' in 'abschrift:api'), the German title, the
SQL condition on the document row alias d (with its parameters) and whether it marks a weak spot (the page draws
it hatched, never by colour alone)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TraitSegment:
    key: str
    title: str
    sql: str
    params: tuple = ()
    weak: bool = False
