"""Per loan account and calendar year: interest, principal and interest share, derived from the
bookings of the loan account (docs/analysis.md, "Finanzlage"): interest = the bookings with role
darlehen_zins there, principal = credits received (instalments, special repayments) minus that
interest. The loan_payment rows of banking exist only for part of the instalments, so they are not
the source; the note says how many there are."""
from __future__ import annotations

import datetime as dt
from .account_coverage import AccountCoverage
from .analysis_run import AnalysisRun
from .german_format import GermanFormat as G
from .loan_year import LoanYear
from .position_period import PositionPeriod


class LoanSummary:
    def __init__(self, run: AnalysisRun, coverage: AccountCoverage):
        self.coverage = coverage
        own = [b for b in run.bookings if b.account_id == coverage.account_id]
        credits = [b for b in own if b.amount_cents > 0 and run.category(b).kind == "transfer"]
        interest = [b for b in own if run.category(b).role == "darlehen_zins"]
        self.instalment_cents = credits[-1].amount_cents if credits else None
        self.instalment_count = len(credits)
        self.statement_rows = sum(1 for i in run.loan_instalments if i.account_id == coverage.account_id)
        years = sorted({b.booking_date.year for b in credits + interest})
        self.years = [LoanYear(year, self._months(year, run.horizon),
                               sum(b.amount_cents for b in credits if b.booking_date.year == year),
                               -sum(b.amount_cents for b in interest if b.booking_date.year == year))
                      for year in years]

    @classmethod
    def for_run(cls, run: AnalysisRun) -> list["LoanSummary"]:
        return [cls(run, c) for c in run.coverage if c.kind == "loan"]

    def year(self, year: int) -> LoanYear | None:
        return next((y for y in self.years if y.year == year), None)

    @property
    def balance_cents(self) -> int | None:
        return self.coverage.balance[1] if self.coverage.balance else None

    @property
    def balance_date(self) -> dt.date | None:
        return self.coverage.balance[0] if self.coverage.balance else None

    @property
    def note(self) -> str:
        parts = ["Zinsen = Zinsbuchungen auf dem Darlehenskonto, Tilgung = eingegangene Raten minus Zinsen "
                 "(aus den Kontoauszügen abgeleitet)."]
        if self.statement_rows < self.instalment_count:
            parts.append(f"Die Bank weist Tilgung und Zins nur für {self.statement_rows} von "
                         f"{self.instalment_count} Ratengutschriften einzeln aus.")
        incomplete = [str(y.year) for y in self.years if y.months < 12]
        if incomplete:
            parts.append(f"Unvollständige Jahre ({', '.join(incomplete)}): nur die genannten Monate.")
        if self.balance_cents is None:
            parts.append("Kein Saldo bekannt.")
        return " ".join(parts)

    def to_dict(self) -> dict:
        return {"label": self.coverage.label, "balance_cents": self.balance_cents,
                "balance_date": None if self.balance_date is None else self.balance_date.isoformat(),
                "instalment_cents": self.instalment_cents, "rows": [y.to_dict() for y in self.years],
                "note": self.note}

    def _months(self, year: int, horizon: dt.date) -> int:
        months = [f"{year:04d}-{m:02d}" for m in range(1, 13)]
        return sum(1 for m in months if m <= PositionPeriod.month_of(horizon) and
                   PositionPeriod.covers(self.coverage, m))

    def balance_part(self) -> tuple[str, str]:
        """(label, value) of the remaining balance for a list of figures"""
        if self.balance_cents is None:
            return f"Restschuld {self.coverage.label}", G.UNKNOWN
        return (f"Restschuld {self.coverage.label} am {G.date(self.balance_date.isoformat())}",
                G.money(self.balance_cents))

    def balance_text(self) -> str:
        label, value = self.balance_part()
        return f"{label}: {value}"
