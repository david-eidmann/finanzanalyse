"""Sorts every booking of the period into the economic view of docs/analysis.md ("Finanzlage"):
own transfers are neither income nor spending, securities purchases (role sparen) are investing,
loan instalments are split into interest (spending) and principal (wealth building) from the loan
account, unclear bookings count by sign."""
from __future__ import annotations

from .analysis_run import AnalysisRun
from .booking import Booking
from .category import Category
from .position_month import PositionMonth
from .position_period import PositionPeriod


class PositionLedger:
    INCOME_PARTS = ("einkommen", "privat", "geschaeft", "kapitalertrag")
    UNCLEAR_LABEL = "Unklar"

    def __init__(self, run: AnalysisRun, period: PositionPeriod):
        self.run, self.period = run, period
        loans = [c for c in run.coverage if c.kind == "loan"]
        self.months = {m: PositionMonth(m, loan_covered=bool(loans) and all(period.covers(c, m) for c in loans))
                       for m in period.months}
        for booking in run.bookings:
            month = self.months.get(booking.month)
            if month is not None:
                self._add(month, booking, run.category(booking))

    def ordered(self) -> list[PositionMonth]:
        return [self.months[m] for m in self.period.months]

    def total(self, attribute: str) -> int:
        """the sum of one PositionMonth attribute over the period (None counts as 0)"""
        return sum(getattr(m, attribute) or 0 for m in self.months.values())

    # --- one booking ---------------------------------------------------------------------
    def _add(self, m: PositionMonth, b: Booking, c: Category) -> None:
        if c.kind == "transfer":
            self._transfer(m, b, c)
        elif c.is_unclear:
            if b.is_debit:
                m.spending[self.UNCLEAR_LABEL] += -b.amount_cents
                m.unclear_spending_cents += -b.amount_cents
            else:
                m.income["unklar"] += b.amount_cents
                m.income_tops[self.UNCLEAR_LABEL] += b.amount_cents
                m.unclear_income_cents += b.amount_cents
        elif c.kind == "income":
            m.income[c.role if c.role in self.INCOME_PARTS else "sonstige"] += b.amount_cents
            m.income_tops[c.top] += b.amount_cents
        elif c.kind == "expense":
            m.spending[c.top] += -b.amount_cents
            if c.role == "hausbau":
                m.building_cents += -b.amount_cents
            if c.role == "darlehen_zins":
                m.interest_cents += -b.amount_cents
                if b.account_kind == "loan":
                    m.loan_interest_cents += -b.amount_cents
            elif c.fixed:
                m.fixed_cents += -b.amount_cents
        # kind neutral (other than unclear): neither income nor spending by definition of the taxonomy

    @staticmethod
    def _transfer(m: PositionMonth, b: Booking, c: Category) -> None:
        if b.account_kind == "loan":
            if b.amount_cents > 0:
                m.loan_received_cents += b.amount_cents
        elif c.role == "darlehen_rate":
            m.instalment_cents += -b.amount_cents
        elif c.role == "sparen":
            m.invested_cents += -b.amount_cents
        elif not b.is_own_transfer:
            m.outside_cents += -b.amount_cents
