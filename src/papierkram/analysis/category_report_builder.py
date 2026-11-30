"""Builds the data of a category report ('papierkram report --kategorie NAME', docs/analysis.md,
"Kategoriebericht") in the contract that CategoryHtmlReport renders and '--json' prints: the net spending
of one top category per month and subcategory over the whole data range, per year, the last 12 complete
months against the 12 before, the counterparties, the largest bookings and the pots the category
cannot contain."""
from __future__ import annotations

import datetime as dt
from typing import Sequence

from .analysis_run import AnalysisRun
from .category import Category
from .category_choice import CategoryChoice
from .category_counterparties import CategoryCounterparties
from .category_outside import CategoryOutside
from .category_spending import CategorySpending
from .month_completeness import MonthCompleteness
from .position_period import PositionPeriod


class CategoryReportBuilder:
    LARGEST = 15
    WINDOW = 12
    DIRECT = "{top} (ohne Unterkategorie)"

    def __init__(self, run: AnalysisRun, choice: CategoryChoice, generated_at: dt.datetime | None = None):
        self.run, self.choice = run, choice
        self.top = choice.top
        self.generated_at = generated_at or dt.datetime.now()
        self.spending = CategorySpending(run, lambda c: c.top == self.top.path, self._part_of)
        accounts = {b.account_id for b in self.spending.bookings}
        bank = [c for c in run.coverage if c.account_id in accounts] or [c for c in run.coverage if c.kind == "giro"]
        self.accounts = bank or list(run.coverage)
        self.completeness = MonthCompleteness(self.accounts)
        self.months = self.completeness.months
        order = [self._part_of(c) for c in (self.top, *choice.subcategories)]
        used = {self.spending.part(b) for b in self.spending.bookings}
        self.parts = [p for p in order[1:] + order[:1] if p in used]

    def _part_of(self, category: Category) -> str:
        return category.name if "/" in category.path else self.DIRECT.format(top=category.path)

    # --- the report ----------------------------------------------------------------------
    def build(self) -> dict:
        recent, before = self._windows()
        in_range = self.spending.in_months(self.months)
        periods = ([("Gesamt", self.months)] + [(y, self._year_months(y)) for y in self._years()]
                   + [("letzte 12 Monate", recent)])
        return {
            "title": f"{self.top.path}: Ausgaben über die Zeit", "kind": "category",
            "generated_at": self.generated_at.isoformat(timespec="seconds"), "today": self.run.today.isoformat(),
            "category": {"name": self.top.path, "role": self.top.role, "parts": self.parts},
            "summary": self._summary(in_range),
            "accounts": [c.label for c in self.accounts],
            "months": [self._month(m) for m in self.months],
            "years": self._year_rows(),
            "comparison": self._comparison(recent, before),
            "counterparties": {"all": CategoryCounterparties(self.run, in_range).build(),
                               "recent": CategoryCounterparties(self.run, self.spending.in_months(recent)).build(),
                               "recent_from": recent[0] if recent else None, "recent_to": recent[-1] if recent else None},
            "largest": self._largest(in_range),
            "outside": {"periods": [label for label, _ in periods],
                        "category": {label: self.spending.total(months) for label, months in periods},
                        "rows": CategoryOutside(self.run, self.choice.rule_set, self.top).build(periods)},
        }

    def _summary(self, bookings) -> dict:
        debits = [b for b in bookings if b.is_debit]
        credits = [b for b in bookings if not b.is_debit]
        complete = self.completeness.complete_months()
        return {"from": self.months[0] if self.months else None, "to": self.months[-1] if self.months else None,
                "months": len(self.months), "complete_months": len(complete),
                "total_cents": self.spending.total(self.months),
                "debit_cents": -sum(b.amount_cents for b in debits), "payments": len(debits),
                "refund_cents": sum(b.amount_cents for b in credits), "refunds": len(credits),
                "average_cents": self._average(complete),
                "incomplete": [{"month": m, "reason": self.completeness.reason(m)}
                               for m in self.months if not self.completeness.complete(m)]}

    def _month(self, month: str) -> dict:
        parts = self.spending.month_parts(month)
        return {"month": month, "complete": self.completeness.complete(month),
                "reason": self.completeness.reason(month), "total_cents": sum(parts.values()),
                "parts": {p: parts[p] for p in self.parts},
                "bookings": sum(1 for b in self.spending.bookings if b.month == month)}

    # --- years ---------------------------------------------------------------------------
    def _years(self) -> list[str]:
        return sorted({m[:4] for m in self.months})

    def _year_months(self, year: str) -> list[str]:
        return [m for m in self.months if m.startswith(year)]

    def _year_rows(self) -> list[dict]:
        rows, previous = [], None
        for year in self._years():
            months = self._year_months(year)
            complete = self.completeness.complete_months(months)
            totals = self.spending.part_totals(months)
            complete_totals = self.spending.part_totals(complete)
            average = self._average(complete)
            change = None if previous in (None, 0) or average is None else round(average / previous - 1, 4)
            rows.append({"year": year, "months": len(months), "complete_months": len(complete),
                         "total_cents": self.spending.total(months), "average_cents": average,
                         "change_share": change,
                         "parts": {p: {"total_cents": totals[p],
                                       "average_cents": round(complete_totals[p] / len(complete)) if complete else None}
                                   for p in self.parts}})
            previous = average
        return rows

    def _average(self, complete_months: Sequence[str]) -> int | None:
        """net spending per complete month (incomplete months would pull the mean down)"""
        return round(self.spending.total(complete_months) / len(complete_months)) if complete_months else None

    # --- last 12 months against the 12 before ----------------------------------------------
    def _windows(self) -> tuple[list[str], list[str]]:
        last = self.completeness.last_complete
        if last is None:
            return [], []
        recent = [PositionPeriod.shift(last, -i) for i in range(self.WINDOW - 1, -1, -1)]
        before = [PositionPeriod.shift(m, -self.WINDOW) for m in recent]
        return recent, before

    def _comparison(self, recent: list[str], before: list[str]) -> dict:
        windows = {"recent": self._window(recent), "before": self._window(before)}
        rows = []
        for p in self.parts + [None]:
            now = windows["recent"]["parts"].get(p) if p else windows["recent"]["total_cents"]
            then = windows["before"]["parts"].get(p) if p else windows["before"]["total_cents"]
            rows.append({"part": p, "recent_cents": now, "before_cents": then,
                         "change_cents": now - then,
                         "change_share": round(now / then - 1, 4) if then and then > 0 else None})
        return {**windows, "rows": rows,
                "comparable": windows["recent"]["complete"] and windows["before"]["complete"]}

    def _window(self, months: list[str]) -> dict:
        complete = self.completeness.complete_months([m for m in months if m in self.months])
        totals = self.spending.part_totals(months)
        return {"from": months[0] if months else None, "to": months[-1] if months else None,
                "complete": bool(months) and len(complete) == len(months),
                "complete_months": len(complete), "total_cents": self.spending.total(months),
                "parts": {p: totals[p] for p in self.parts}}

    # --- single bookings -------------------------------------------------------------------
    def _largest(self, bookings) -> list[dict]:
        debits = sorted((b for b in bookings if b.is_debit), key=lambda b: (b.amount_cents, b.booking_date))
        return [{"id": b.id, "date": b.booking_date.isoformat(), "amount_cents": -b.amount_cents,
                 "counterparty": self.run.counterparty(b).name, "part": self.spending.part(b),
                 "purpose": " ".join(b.purpose.split())[:90]} for b in debits[:self.LARGEST]]
