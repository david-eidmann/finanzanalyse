"""The taxonomy and the ordered rules as read from regeln/: categories by path, rules in file order
(the first match wins), the one 'unklar' category for bookings no rule matches."""
from __future__ import annotations

import difflib
from collections.abc import Iterable

from .analysis_error import AnalysisError
from .category import Category
from .rule import Rule


class RuleSet:
    def __init__(self, categories: Iterable[Category], rules: Iterable[Rule]):
        self.categories: dict[str, Category] = {}
        for c in categories:
            if c.path in self.categories:
                raise AnalysisError(f"Kategorie '{c.path}' doppelt")
            self.categories[c.path] = c
        self.rules: list[Rule] = list(rules)
        unclear = [c for c in self.categories.values() if c.is_unclear]
        if len(unclear) != 1:
            raise AnalysisError(f"genau eine Kategorie mit rolle 'unklar' nötig, gefunden: {len(unclear)} "
                                f"({', '.join(c.path for c in unclear) or '-'})")
        self.unclear: Category = unclear[0]

    def category(self, path: str) -> Category:
        """the category with this path; an unknown path is an AnalysisError naming close matches"""
        found = self.categories.get(path.strip().strip("/"))
        if found is not None:
            return found
        lower = {p.lower(): p for p in self.categories}
        close = difflib.get_close_matches(path.lower(), list(lower), n=5, cutoff=0.5)
        close += [p.lower() for p in self.categories if path.lower() in p.lower() and p.lower() not in close]
        hint = f" - meintest du: {', '.join(lower[c] for c in close[:5])}?" if close else ""
        raise AnalysisError(f"Kategorie '{path}' gibt es nicht in kategorien.toml{hint}")

    def rule(self, name: str) -> Rule | None:
        return next((r for r in self.rules if r.name == name), None)
