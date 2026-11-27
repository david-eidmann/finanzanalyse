"""Section 4: financial position (tiles, months, categories, loan, depot)."""
from __future__ import annotations

from .german_format import GermanFormat as G
from .html_table import HtmlTable
from .html_text import HtmlText as H
from .month_chart import MonthChart
from .raw_html import RawHtml


class PositionSection:
    ID = "finanzlage"
    TITLE = "Finanzlage"

    def __init__(self):
        self._chart = MonthChart()

    def render(self, data: dict) -> RawHtml:
        pos = data["position"]
        period = pos["period"]
        parts = [H.el("h2", self.TITLE),
                 H.el("p", f"Zeitraum {G.date(period['from'])} - {G.date(period['to'])} "
                           f"({period['months']} Monate)", "small"),
                 self._tiles(pos["figures"]),
                 H.el("h4", "Einnahmen und Ausgaben pro Monat"), self._chart.render(pos["months"]),
                 H.el("h4", "Kategorien"), self._categories(pos["categories"]),
                 H.el("h4", "Darlehen"), self._loan(pos["loan"]),
                 H.el("h4", "Depot"), self._depot(pos["depot"])]
        return H.el("section", H.join(parts), id=self.ID)

    @staticmethod
    def _tiles(figures: list[dict]) -> RawHtml:
        if not figures:
            return H.el("p", "keine Einträge", "empty")
        tiles = []
        for f in figures:
            inner = [H.el("div", f["label"], "label"), H.el("div", f["value_text"], "value"),
                     H.el("div", f["period_text"], "small")]
            if f["parts"]:
                inner.append(H.el("ul", H.join(H.el("li", f"{p['label']}: {p['value_text']}")
                                               for p in f["parts"])))
            if f["coverage_text"]:
                inner.append(H.el("div", f["coverage_text"], "small"))
            tiles.append(H.el("div", H.join(inner), "tile"))
        return H.el("div", H.join(tiles), "tiles")

    @staticmethod
    def _categories(categories: list[dict]) -> RawHtml:
        if not categories:
            return H.el("p", "keine Einträge", "empty")
        table = HtmlTable(["Kategorie", "pro Monat", "gesamt", "Anteil"], numeric=(1, 2))
        for c in categories:
            width = round(c["share"] * 100, 1)
            share = H.el("div", H.join([RawHtml(f'<i style="width:{width}%"></i>'), G.percent(c["share"])]),
                         "share")
            total = H.el("span", G.money(c["total_cents"]), "credit" if c["kind"] == "income" else None)
            table.add_row([c["category"], G.money(c["monthly_cents"]), total, share])
        return table.render()

    @staticmethod
    def _loan(loan: dict | None) -> RawHtml:
        if loan is None:
            return H.el("p", "keine Einträge", "empty")
        head = (f"{loan['label']}: Saldo {G.money(loan['balance_cents'])} am {G.date(loan['balance_date'])}, "
                f"Rate {G.money(loan['instalment_cents'])}")
        table = HtmlTable(["Jahr", "Monate", "Zinsen", "Tilgung", "Zinsanteil"], numeric=(0, 1, 2, 3, 4))
        for r in loan["rows"]:
            table.add_row([str(r["year"]), str(r["months"]), G.money(r["interest_cents"]),
                           G.money(r["principal_cents"]), G.percent(r["interest_share"])])
        return H.join([H.el("p", head), table.render(), H.el("p", loan["note"], "small")])

    @staticmethod
    def _depot(depot: dict | None) -> RawHtml:
        if depot is None:
            return H.el("p", "keine Einträge", "empty")
        head = (f"Wert {G.money(depot['value_cents'])} am {G.date(depot['date'])}; größte Position "
                f"{depot['largest_name']} ({G.percent(depot['largest_share'])})")
        shares = H.el("ul", H.join(H.el("li", f"{s['label']}: {G.percent(s['share'])}")
                                   for s in depot["shares"]))
        table = HtmlTable(["Position", "Art", "Wert", "Anteil"], numeric=(2, 3))
        for p in depot["positions"]:
            table.add_row([p["name"], p["kind"], G.money(p["value_cents"]), G.percent(p["share"])])
        return H.join([H.el("p", head), shares, table.render(), H.el("p", depot["note"], "small")])
