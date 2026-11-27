"""Renders the analysis report dict (as printed by `finanz report --json`) as one standalone HTML page."""
from __future__ import annotations

from .coverage_section import CoverageSection
from .findings_section import FindingsSection
from .german_format import GermanFormat as G
from .html_text import HtmlText as H
from .insurance_section import InsuranceSection
from .position_section import PositionSection
from .recurring_section import RecurringSection
from .report_styles import ReportStyles


class HtmlReport:
    def __init__(self):
        self._sections = [FindingsSection(), RecurringSection(), InsuranceSection(), PositionSection(),
                          CoverageSection()]

    def render(self, data: dict) -> str:
        title = data["title"]
        nav = H.el("nav", H.el("ul", H.join(
            H.el("li", H.el("a", s.TITLE, href=f"#{s.ID}")) for s in self._sections)))
        header = H.el("header", H.join([
            H.el("h1", title),
            H.el("p", f"Stand {G.date(data['today'])} (erstellt {G.timestamp(data['generated_at'])})", "stand"),
            H.el("p", self._summary(data["summary"]), "summary")]), "top")
        main = H.el("main", H.join(s.render(data) for s in self._sections))
        return ("<!DOCTYPE html>\n"
                '<html lang="de"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                f"<title>{H.esc(title)}</title><style>{ReportStyles.CSS}</style></head>"
                f"<body>{header}{nav}{main}</body></html>\n")

    @staticmethod
    def _summary(s: dict) -> str:
        return (f"{s['findings']} Auffälligkeiten, zusammen ≈ {G.money(s['annual_effect_cents'])} pro Jahr; "
                f"{s['recurring_series']} wiederkehrende Zahlungen mit {G.money(s['recurring_annual_cents'])} "
                f"pro Jahr; unklar: {G.percent(s['unclear_share_count'], 1)} der Buchungen, "
                f"{G.percent(s['unclear_share_volume'], 1)} des Umsatzes")
