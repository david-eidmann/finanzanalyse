"""Invented bookings for the category report tests: food from 15.01.2023 to 20.10.2026 (first and last month
incomplete), a supermarket every month except 08/2024, a bakery every third month, one refund, one booking
on the top category itself, plus cash, an unknown merchant and unclear bookings for the 'not contained' pots."""
from __future__ import annotations

import datetime as dt

from analysis.run_factory import TAXONOMY, RunFactory
from finanzanalyse.analysis.analysis_run import AnalysisRun
from finanzanalyse.analysis.category import Category
from finanzanalyse.analysis.category_choice import CategoryChoice
from finanzanalyse.analysis.rule_set import RuleSet

SUPERMARKET = Category("Lebensmittel/Supermarkt", "expense", "lebensmittel")
BAKERY = Category("Lebensmittel/Bäcker", "expense", "lebensmittel")


class CategoryReportCase:
    START, HORIZON = dt.date(2023, 1, 15), dt.date(2026, 10, 20)

    @classmethod
    def rule_set(cls) -> RuleSet:
        return RuleSet([*TAXONOMY.values(), SUPERMARKET, BAKERY], [])

    @classmethod
    def choice(cls, name: str = "Lebensmittel") -> CategoryChoice:
        return CategoryChoice(cls.rule_set(), name)

    @classmethod
    def run(cls) -> AnalysisRun:
        f = RunFactory(start=cls.START, horizon=cls.HORIZON)
        f.booking(dt.date(2023, 1, 20), -7000, "Frischmarkt Muster", SUPERMARKET)
        month = dt.date(2023, 2, 5)
        i = 0
        while month <= dt.date(2026, 10, 5):
            if month == dt.date(2024, 8, 5):
                month, i = RunFactory.add_months(month, 1), i + 1
                continue
            f.booking(month, -10000, "Frischmarkt Muster", SUPERMARKET)
            if i % 3 == 0:
                f.booking(month + dt.timedelta(days=3), -2000, "Backstube Beispiel", BAKERY)
            month, i = RunFactory.add_months(month, 1), i + 1
        f.booking(dt.date(2024, 5, 20), 3000, "Frischmarkt Muster", SUPERMARKET)       # refund
        f.booking(dt.date(2025, 6, 11), -45000, "Hofgut Erfunden", SUPERMARKET)        # the largest
        f.booking(dt.date(2025, 7, 1), -500, "Wochenmarkt", "Lebensmittel")            # top category itself
        f.booking(dt.date(2025, 3, 3), -5000, "Automat", "Bargeld")
        f.booking(dt.date(2025, 3, 4), -1234, "Kartenzahlung", "Händler unbekannt")
        f.booking(dt.date(2025, 3, 5), -999, "Irgendwer")                               # unclear debit
        f.booking(dt.date(2025, 3, 6), 500, "Irgendwer")                                # unclear credit
        return f.build()
