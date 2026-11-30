"""Builds the data of the report (docs/analysis.md, "Bericht") in the contract that HtmlReport renders
and 'papierkram report --json' prints; tests/analysis/report_fixture.py is that contract by example."""
from __future__ import annotations

import datetime as dt

from ..contracts.akte_record import AkteRecord
from .analysis_run import AnalysisRun
from .categorize_result import CategorizeResult
from .finding import Finding
from .insurance_overview import InsuranceOverview
from .loan_summary import LoanSummary
from .position_calculator import PositionCalculator
from .report_coverage import ReportCoverage
from .report_findings import ReportFindings
from .report_recurring import ReportRecurring


class ReportBuilder:
    TITLE = "Finanzbericht"

    def __init__(self, run: AnalysisRun, findings: list[Finding], categorized: CategorizeResult,
                 akten: list[AkteRecord] = (), depot: dict | None = None, generated_at: dt.datetime | None = None):
        """depot: DepotSummary(...).to_dict() (None: no depot)"""
        self.run, self.findings, self.categorized = run, list(findings), categorized
        self.akten, self.depot = list(akten), depot
        self.generated_at = generated_at or dt.datetime.now()

    def build(self) -> dict:
        recurring = ReportRecurring(self.run)
        running = recurring.running_debits()
        open_findings = [f for f in self.findings if f.decision is None]
        return {
            "title": self.TITLE, "generated_at": self.generated_at.isoformat(timespec="seconds"),
            "today": self.run.today.isoformat(),
            "summary": {"findings": len(self.findings),
                        "annual_effect_cents": sum(f.annual_effect_cents for f in open_findings),
                        "recurring_series": len(running),
                        "recurring_annual_cents": sum(s.annual_cents for s in running),
                        "unclear_share_count": round(self.categorized.unclear_share, 4),
                        "unclear_share_volume": round(self.categorized.unclear_volume_share, 4)},
            "findings": ReportFindings(self.run, self.findings).items(),
            "recurring": recurring.items(),
            "insurance": InsuranceOverview(self.run, self.akten).build(),
            "position": PositionCalculator(self.run, LoanSummary.for_run(self.run), self.depot).build(),
            "coverage": ReportCoverage(self.run, self.categorized).build(),
        }
