"""The effective category of one booking and where it comes from."""
from __future__ import annotations

from dataclasses import dataclass

from .category import Category


@dataclass(frozen=True)
class Assignment:
    booking_id: int
    category: Category                     # the effective one: manual wins, no rule = the 'unklar' category
    assigned_by: str                       # manual | rule | none
    rule_name: str | None = None           # the rule that matched (also shown when a manual one overrides it)
    rule_category: Category | None = None  # what that rule says, when a manual assignment overrides it
