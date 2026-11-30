"""Income vs. spending per month as CSS bars (no JavaScript), plus an accessible table."""
from __future__ import annotations

from .german_format import GermanFormat as G
from .html_table import HtmlTable
from .html_text import HtmlText as H
from .raw_html import RawHtml

_SERIES = [("income_cents", "Einnahmen", "income", False), ("spending_cents", "Ausgaben", "spend", False),
           ("principal_cents", "Tilgung", "principal", True), ("invested_cents", "Investiert", "invest", True)]


class MonthChart:
    def render(self, months: list[dict]) -> RawHtml:
        if not months:
            return H.el("p", "keine Einträge", "empty")
        top = max((m[key] for m in months for key, _, _, _ in _SERIES), default=0) or 1
        legend = H.el("div", H.join(
            H.el("span", H.join([RawHtml(f'<i class="{css}"></i>'), label])) for _, label, css, _ in _SERIES),
            "legend")
        rows = []
        for m in months:
            bars = []
            for key, label, css, thin in _SERIES:
                width = round(m[key] / top * 100, 1)
                bar = H.join([RawHtml(f'<b class="{css}" style="width:{width}%"></b>'),
                              H.el("span", G.money(m[key]))])
                bars.append(H.el("div", bar, "bar thin" if thin else "bar", title=f"{label}: {G.money(m[key])}"))
            rows.append(H.el("div", H.join([H.el("div", G.month(m["month"]), "ml"),
                                            H.el("div", H.join(bars))]), "mrow"))
        table = HtmlTable(["Monat", "Einnahmen", "Ausgaben", "Tilgung", "Investiert"], numeric=(1, 2, 3, 4))
        for m in months:
            table.add_row([G.month(m["month"])] + [G.money(m[k]) for k, _, _, _ in _SERIES])
        chart = H.el("div", H.join([legend] + rows), "chart", role="group", aria_label="Einnahmen und Ausgaben pro Monat")
        details = H.el("details", H.join([H.el("summary", "Werte als Tabelle"), table.render()]))
        return H.join([chart, details])
