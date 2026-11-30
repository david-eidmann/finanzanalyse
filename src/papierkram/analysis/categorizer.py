"""Applies the ordered rules of a RuleSet to one booking: the first rule whose conditions all match
decides; explain() also names the later rules that would have matched (to spot overlaps)."""
from __future__ import annotations

from .booking import Booking
from .counterparty import Counterparty
from .rule import Rule
from .rule_set import RuleSet


class Categorizer:
    def __init__(self, rule_set: RuleSet):
        self.rule_set = rule_set

    def match(self, booking: Booking, counterparty: Counterparty) -> Rule | None:
        return next((r for r in self.rule_set.rules if r.matches(booking, counterparty)), None)

    def explain(self, booking: Booking, counterparty: Counterparty) -> list[str]:
        """German lines: the winning rule with its conditions and category, later matching rules"""
        matching = [r for r in self.rule_set.rules if r.matches(booking, counterparty)]
        if not matching:
            return [f"Keine Regel passt -> Kategorie '{self.rule_set.unclear.path}'."]
        first = matching[0]
        lines = [f"Regel Nr. {first.position} '{first.name}' -> Kategorie '{first.category.path}', weil:"]
        lines += [f"  - {c}" for c in first.conditions()]
        if len(matching) > 1:
            later = ", ".join(f"'{r.name}' (Nr. {r.position}, {r.category.path})" for r in matching[1:])
            lines.append(f"Ebenfalls passend, aber später in regeln.toml (ohne Wirkung): {later}")
        return lines
