"""Renders the category report dict ('papierkram report --kategorie NAME --json') as one standalone HTML page:
header, monthly chart, years, last 12 months, counterparties, largest bookings, what is not contained."""
from __future__ import annotations

from .category_chart import CategoryChart
from .category_detail_section import CategoryDetailSection
from .category_outside_section import CategoryOutsideSection
from .german_format import GermanFormat as G
from .html_page import HtmlPage
from .html_table import HtmlTable
from .html_text import HtmlText as H
from .raw_html import RawHtml


class CategoryHtmlReport:
    NAV = (("verlauf", "Pro Monat"), ("jahre", "Pro Jahr"), ("vergleich", "Letzte 12 Monate"),
           ("gegenparteien", "Gegenparteien"), ("einzelbuchungen", "Größte Buchungen"),
           ("nicht-enthalten", "Nicht enthalten"))

    def render(self, data: dict) -> str:
        detail = CategoryDetailSection()
        main = H.join([self._months(data), self._years(data), self._comparison(data),
                       detail.counterparties(data), detail.largest(data), CategoryOutsideSection().render(data)])
        return HtmlPage(CategoryChart.CSS, CategoryChart.SCRIPT).render(data, self._header(data), self.NAV, main)

    @staticmethod
    def change(share: float | None) -> str:
        if share is None:
            return G.UNKNOWN
        return "±0 %" if round(share * 100) == 0 else G.number(share * 100, 0, signed=True) + " %"

    # --- header ----------------------------------------------------------------------------
    def _header(self, data: dict) -> list[str]:
        s, name = data["summary"], data["category"]["name"]
        if not s["months"]:
            return [f"Für {name} liegen keine Buchungen vor."]
        refunds = f"{s['refunds']} {'Buchung' if s['refunds'] == 1 else 'Buchungen'}, {G.money(s['refund_cents'])}"
        return [
            f"{name} von {G.month(s['from'])} bis {G.month(s['to'])} ({s['months']} Monate, davon "
            f"{s['complete_months']} vollständig in den Daten): zusammen {G.money(s['total_cents'])} aus "
            f"{s['payments']} Zahlungen, im Mittel {G.money(s['average_cents'])} pro vollständigem Monat.",
            f"Alle Beträge sind Ausgaben abzüglich Erstattungen und Gutschriften in der Kategorie "
            f"({refunds}). Konten: {', '.join(data['accounts']) or '–'}."]

    # --- per month -------------------------------------------------------------------------
    def _months(self, data: dict) -> RawHtml:
        s = data["summary"]
        parts = [H.el("h2", "Pro Monat"),
                 CategoryChart().render(data["months"], data["category"]["parts"],
                                        f"{data['category']['name']} pro Monat nach Unterkategorie")]
        if s["incomplete"]:
            items = [f"{G.month(i['month'])}: {i['reason']}" for i in s["incomplete"]]
            parts.append(H.el("p", "Nicht vollständig in den Daten (zählen in den Summen, nicht in den Mittelwerten): "
                          + "; ".join(items[:6]) + (f" und {len(items) - 6} weitere" if len(items) > 6 else ""),
                              "small"))
        return H.el("section", H.join(parts), id="verlauf")

    # --- per year --------------------------------------------------------------------------
    def _years(self, data: dict) -> RawHtml:
        years, names = data["years"], data["category"]["parts"]
        parts = [H.el("h2", "Pro Jahr")]
        if not years:
            return H.el("section", H.join(parts + [H.el("p", "keine Einträge", "empty")]), id="jahre")
        top = max((y["average_cents"] or 0 for y in years), default=0) or 1
        table = HtmlTable(["Jahr", "Monate (vollständig)", "Summe", "Mittel pro Monat", "zum Vorjahr", ""],
                          numeric=(1, 2, 3, 4))
        for y in years:
            width = round(max(y["average_cents"] or 0, 0) / top * 100, 1)
            bar = H.el("div", RawHtml(f'<i style="width:{width}%"></i>'), "share")
            table.add_row([y["year"], f"{y['months']} ({y['complete_months']})", G.money(y["total_cents"]),
                           G.money(y["average_cents"]), self.change(y["change_share"]), bar])
        parts.append(table.render())
        parts.append(H.el("p", "Mittel pro Monat und Veränderung nur aus vollständigen Monaten; die Summe enthält alle "
                               "Monate des Jahres in den Daten.", "small"))
        if len(names) > 1:
            parts.append(H.el("h4", "Nach Unterkategorie (Summe, darunter Mittel pro vollständigem Monat)"))
            sub = HtmlTable(["Unterkategorie", *(y["year"] for y in years)], numeric=tuple(range(1, len(years) + 1)))
            for name in names:
                sub.add_row([name, *(self._cell(y["parts"][name]) for y in years)])
            parts.append(sub.render())
        return H.el("section", H.join(parts), id="jahre")

    @staticmethod
    def _cell(value: dict) -> RawHtml:
        return H.join([G.money(value["total_cents"]), H.el("div", f"Ø {G.money(value['average_cents'])}", "small")])

    # --- last 12 months --------------------------------------------------------------------
    def _comparison(self, data: dict) -> RawHtml:
        c = data["comparison"]
        recent, before = c["recent"], c["before"]
        parts = [H.el("h2", "Letzte 12 Monate")]
        if recent["from"] is None:
            return H.el("section", H.join(parts + [H.el("p", "kein vollständiger Monat in den Daten", "empty")]),
                        id="vergleich")
        now = f"{G.month(recent['from'])} - {G.month(recent['to'])}"
        then = f"{G.month(before['from'])} - {G.month(before['to'])}"
        parts.append(H.el("p", f"Die letzten 12 vollständigen Monate ({now}) gegen die 12 davor ({then})."))
        table = HtmlTable(["", now, then, "Unterschied", "in %"], numeric=(1, 2, 3, 4))
        for r in c["rows"]:
            table.add_row([r["part"] or "Summe", G.money(r["recent_cents"]), G.money(r["before_cents"]),
                           G.money(r["change_cents"]), self.change(r["change_share"])],
                          None if r["part"] else "total")
        parts.append(table.render())
        if not c["comparable"]:
            parts.append(H.el("p", f"Nicht voll vergleichbar: vollständig sind {recent['complete_months']} bzw. "
                                   f"{before['complete_months']} der je 12 Monate.", "small"))
        return H.el("section", H.join(parts), id="vergleich")
