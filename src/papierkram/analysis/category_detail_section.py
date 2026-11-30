"""Category report: who receives the money (whole range and last 12 months) and the largest single bookings."""
from __future__ import annotations

from .german_format import GermanFormat as G
from .html_table import HtmlTable
from .html_text import HtmlText as H
from .raw_html import RawHtml


class CategoryDetailSection:
    def counterparties(self, data: dict) -> RawHtml:
        cps = data["counterparties"]
        s = data["summary"]
        parts = [H.el("h2", "Gegenparteien"),
                 H.el("h4", f"Gesamter Zeitraum ({G.month(s['from'])} - {G.month(s['to'])})"),
                 self._table(cps["all"])]
        if cps["recent_from"]:
            parts += [H.el("h4", f"Letzte 12 Monate ({G.month(cps['recent_from'])} - {G.month(cps['recent_to'])})"),
                      self._table(cps["recent"])]
        parts.append(H.el("p", "Summe = Zahlungen abzüglich Erstattungen; Ø Zahlung = Mittel der Abbuchungen. Eine "
                               "Gegenpartei „über PayPal“ o. Ä. ist der Händler, den der Zahlungsdienst nennt.", "small"))
        return H.el("section", H.join(parts), id="gegenparteien")

    @staticmethod
    def _table(block: dict) -> RawHtml:
        if not block["items"]:
            return H.el("p", "keine Einträge", "empty")
        total = block["total_cents"]
        table = HtmlTable(["Gegenpartei", "Summe", "Anteil", "Zahlungen", "Ø Zahlung", "erste", "letzte"],
                          numeric=(1, 3, 4))
        for i in block["items"]:
            name = i["name"] + (f" (über {i['via']})" if i["via"] and i["resolved"] else "")
            if i["refunds"]:
                name += f", {i['refunds']} Erstattung{'en' if i['refunds'] > 1 else ''}"
            table.add_row([name, G.money(i["total_cents"]), CategoryDetailSection._share(i["total_cents"], total),
                           str(i["payments"]), G.money(i["average_cents"]), G.date(i["first"]), G.date(i["last"])])
        rest = block["rest"]
        if rest["counterparties"]:
            table.add_row([f"übrige {rest['counterparties']} Gegenparteien", G.money(rest["total_cents"]),
                           CategoryDetailSection._share(rest["total_cents"], total), str(rest["payments"]),
                           "", "", ""], "subrow")
        table.add_row(["Summe", G.money(total), "", "", "", "", ""], "total")
        return table.render()

    @staticmethod
    def _share(cents: int, total: int) -> RawHtml:
        share = cents / total if total > 0 else 0
        width = round(min(max(share, 0), 1) * 100, 1)
        return H.el("div", H.join([RawHtml(f'<i style="width:{width}%"></i>'), G.percent(share)]), "share")

    @staticmethod
    def largest(data: dict) -> RawHtml:
        parts = [H.el("h2", "Größte Buchungen")]
        if not data["largest"]:
            parts.append(H.el("p", "keine Einträge", "empty"))
        else:
            table = HtmlTable(["Datum", "Betrag", "Gegenpartei", "Unterkategorie", "Verwendungszweck", "Id"],
                              numeric=(1, 5))
            for b in data["largest"]:
                table.add_row([G.date(b["date"]), G.money(b["amount_cents"]), b["counterparty"], b["part"],
                               b["purpose"], str(b["id"])])
            parts.append(table.render())
            parts.append(H.el("p", "Gehört eine davon nicht hierher: papierkram categorize --explain <Id>.", "small"))
        return H.el("section", H.join(parts), id="einzelbuchungen")
