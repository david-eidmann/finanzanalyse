"""The top category Gunnar asks a category report for ('papierkram report --kategorie Lebensmittel'):
found by name, ignoring case, among the top categories of kategorien.toml, with its subcategories in
file order. An unknown name is an AnalysisError that lists the valid ones."""
from __future__ import annotations

import re

from .analysis_error import AnalysisError
from .category import Category
from .rule_set import RuleSet


class CategoryChoice:
    _UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})

    def __init__(self, rule_set: RuleSet, name: str):
        tops = [c for c in rule_set.categories.values() if "/" not in c.path]
        wanted = name.strip().casefold()
        found = [c for c in tops if c.path.casefold() == wanted]
        if not found:
            raise AnalysisError(f"Kategorie '{name}' ist keine Oberkategorie in kategorien.toml; möglich: "
                                f"{', '.join(sorted((c.path for c in tops), key=str.casefold))}")
        self.top: Category = found[0]
        self.subcategories: tuple[Category, ...] = tuple(
            c for c in rule_set.categories.values() if c.path.startswith(self.top.path + "/"))
        self.rule_set = rule_set

    @property
    def slug(self) -> str:
        """'Händler unbekannt' -> 'haendler_unbekannt' (for the file name)"""
        text = self.top.path.casefold().translate(self._UMLAUTS)
        return re.sub(r"[^a-z0-9]+", "_", text).strip("_") or "kategorie"
