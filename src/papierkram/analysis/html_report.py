"""Renders the analysis report dict (as printed by `papierkram report --json`) as one standalone HTML page."""
from __future__ import annotations

from .coverage_section import CoverageSection
from .findings_section import FindingsSection
from .german_format import GermanFormat as G
from .html_page import HtmlPage
from .html_text import HtmlText as H
from .insurance_section import InsuranceSection
from .position_section import PositionSection
from .recurring_section import RecurringSection


class HtmlReport:
    def __init__(self):
        self._sections = [FindingsSection(), RecurringSection(), InsuranceSection(), PositionSection(),
                          CoverageSection()]

    def render(self, data: dict) -> str:
        main = H.join(s.render(data) for s in self._sections)
        return HtmlPage().render(data, [self._summary(data["summary"])],
                                 [(s.ID, s.TITLE) for s in self._sections], main)

    @staticmethod
    def _summary(s: dict) -> str:
        return (f"{s['findings']} Auffälligkeiten, zusammen ≈ {G.money(s['annual_effect_cents'])} pro Jahr; "
                f"{s['recurring_series']} wiederkehrende Zahlungen mit {G.money(s['recurring_annual_cents'])} "
                f"pro Jahr; unklar: {G.percent(s['unclear_share_count'], 1)} der Buchungen, "
                f"{G.percent(s['unclear_share_volume'], 1)} des Umsatzes")
