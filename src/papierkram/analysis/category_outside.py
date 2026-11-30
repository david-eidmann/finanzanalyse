"""What a category report cannot contain (docs/analysis.md, "Kategoriebericht"): money whose purpose the
data does not show - card payments and payment services without a readable merchant, cash, online
marketplaces, credit card statements, uncategorised debits. The report shows these pots for the same
periods as the category, without guessing which share of them belongs to it.

The pots are chosen by role; online marketplaces have no role of their own in the taxonomy and are found
by the path ONLINE_PATH (a deviation, see docs)."""
from __future__ import annotations

from typing import Sequence

from .analysis_run import AnalysisRun
from .category import Category
from .category_spending import CategorySpending
from .rule_set import RuleSet


class CategoryOutside:
    ONLINE_PATH = "Konsum/Onlinehandel"
    # (label, role or None, path or None, debits only, what the pot is)
    POTS = (
        ("Händler unbekannt", "haendler_unbekannt", None, False,
         "Kartenzahlungen und Zahlungsdienste (z. B. PayPal), bei denen der Händler in der Buchung nicht steht"),
        ("Bargeld", "bargeld", None, False, "Abhebungen; wofür das Bargeld ausgegeben wurde, steht nicht in den Daten"),
        ("Onlinehandel", None, ONLINE_PATH, False,
         "Marktplätze und Versandhandel; welche Artikel bestellt wurden, steht nicht in den Daten"),
        ("Kreditkartenabrechnungen", "kreditkarte", None, False,
         "Sammelbuchungen der Karte; die Einzelumsätze sind nicht importiert"),
        ("Unklar", "unklar", None, True, "Abgänge, auf die keine Regel passt (nur Abgänge)"),
    )

    def __init__(self, run: AnalysisRun, rule_set: RuleSet, chosen: Category):
        self.run, self.rule_set, self.chosen = run, rule_set, chosen

    def build(self, periods: Sequence[tuple[str, Sequence[str]]]) -> list[dict]:
        """periods: (label, months); one row per pot with the net sum per period label and its parts"""
        rows = []
        for label, role, path, debits_only, note in self.POTS:
            members = [c for c in self.rule_set.categories.values() if self._member(c, role, path)]
            if any(c.top == self.chosen.path for c in members):
                continue                         # the pot is (part of) the chosen category itself
            if not members:
                rows.append({"label": label, "note": note, "missing": self._missing(role, path), "values": {},
                             "parts": []})
                continue
            paths = {c.path for c in members}
            spending = CategorySpending(self.run, lambda c, p=paths: c.path in p, lambda c: c.path,
                                        debits_only=debits_only)
            parts = sorted({spending.part(b) for b in spending.bookings})
            rows.append({
                "label": label, "note": note, "missing": "",
                "values": {name: spending.total(months) for name, months in periods},
                "parts": [{"label": p, "values": {name: spending.part_totals(months)[p] for name, months in periods}}
                          for p in parts] if len(parts) > 1 else []})
        return rows

    @staticmethod
    def _member(c: Category, role: str | None, path: str | None) -> bool:
        if role is not None:
            return c.role == role
        return c.path == path or c.path.startswith(f"{path}/")

    @staticmethod
    def _missing(role: str | None, path: str | None) -> str:
        return (f"keine Kategorie mit Rolle '{role}' in kategorien.toml" if role
                else f"keine Kategorie '{path}' in kategorien.toml")
