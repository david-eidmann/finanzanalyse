"""Section 5: data coverage."""
from __future__ import annotations

from .german_format import GermanFormat as G
from .html_table import HtmlTable
from .html_text import HtmlText as H
from .raw_html import RawHtml


class CoverageSection:
    ID = "datenabdeckung"
    TITLE = "Datenabdeckung"

    def render(self, data: dict) -> RawHtml:
        cov = data["coverage"]
        parts = [H.el("h2", self.TITLE)]
        if cov["accounts"]:
            table = HtmlTable(["Konto", "Zeitraum", "Buchungen", "vollständig ab", "Kontostand", "Hinweise"],
                              numeric=(2,))
            for a in cov["accounts"]:
                notes = H.el("ul", H.join(H.el("li", n) for n in a["notes"])) if a["notes"] else ""
                balance = G.UNKNOWN if a["balance_text"] is None else a["balance_text"]
                table.add_row([a["label"], f"{G.date(a['from'])} - {G.date(a['to'])}", str(a["bookings"]),
                               G.date(a["complete_from"]), balance, notes])
            parts.append(table.render())
        else:
            parts.append(H.el("p", "keine Einträge", "empty"))
        c = cov["categorized"]
        parts.append(H.el("p", (
            f"{c['unclear']} von {c['bookings']} Buchungen unklar ({G.percent(c['share_count'], 1)}), "
            f"{G.money(c['unclear_volume_cents'])} von {G.money(c['volume_cents'])} Umsatz "
            f"({G.percent(c['share_volume'], 1)})")))
        if cov["notes"]:
            parts.append(H.el("ul", H.join(H.el("li", n) for n in cov["notes"])))
        else:
            parts.append(H.el("p", "keine Einträge", "empty"))
        return H.el("section", H.join(parts), id=self.ID)
