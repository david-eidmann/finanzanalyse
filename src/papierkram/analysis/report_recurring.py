"""The recurring part of the report: the periodic series that run, plus those that ended within the
last year (docs/analysis.md, "Bericht"). Irregular habits (interval 0) stay in 'papierkram recurring'."""
from __future__ import annotations

import datetime as dt

from .analysis_run import AnalysisRun
from .recurring_series import RecurringSeries


class ReportRecurring:
    ENDED_SHOWN_DAYS = 365

    def __init__(self, run: AnalysisRun):
        self.run = run
        since = run.horizon - dt.timedelta(days=self.ENDED_SHOWN_DAYS)
        self.series = [s for s in run.series
                       if s.is_periodic and (s.status != "ended" or s.last_seen >= since)]

    def running_debits(self) -> list[RecurringSeries]:
        return [s for s in self.series if s.status != "ended" and s.direction == "debit"]

    def items(self) -> list[dict]:
        return [self._series(s) for s in self.series]

    def _series(self, s: RecurringSeries) -> dict:
        category = self.run.series_category(s)
        return {"key": s.key, "counterparty": s.counterparty.name, "via": s.counterparty.via,
                "category": category.path, "fixed": category.fixed, "direction": s.direction,
                "interval_months": s.interval_months, "interval_label": s.interval_label,
                "typical_cents": s.typical_cents, "annual_cents": s.annual_cents, "amount_kind": s.amount_kind,
                "first_seen": s.first_seen.isoformat(), "last_seen": s.last_seen.isoformat(),
                "next_expected": None if s.next_expected is None else s.next_expected.isoformat(),
                "status": s.status, "status_label": s.status_label, "count": len(s.bookings),
                "akte_key": self.run.series_akte(s),
                "price_steps": [{"date": p.date.isoformat(), "old_cents": p.old_cents, "new_cents": p.new_cents,
                                 "pct": round(p.pct, 1),
                                 "pct_per_year": None if p.pct_per_year is None else round(p.pct_per_year, 1)}
                                for p in s.price_steps]}
