"""One mark Gunnar can set on the review page (the set: AnnotationMarks.MARKS)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AnnotationMark:
    name: str                                 # key in the JSON file
    label: str                                # short German button text
    hint: str                                 # tooltip
    mechanical: bool                          # True: 'scan anmerkungen anwenden' makes a step of it
    values: tuple[int, ...] | None = None     # None: a plain switch; else the allowed values (e.g. degrees)
