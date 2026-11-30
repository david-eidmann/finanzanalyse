"""Section 2: recurring payments (debits, then regular income)."""
from __future__ import annotations

from .german_format import GermanFormat as G
from .html_table import HtmlTable
from .html_text import HtmlText as H
from .raw_html import RawHtml

_HEADERS = ["Gegenpartei", "Kategorie", "Intervall", "Betrag", "pro Jahr", "seit", "zuletzt",
            "nächste", "Status"]


class RecurringSection:
    ID = "wiederkehrend"
    TITLE = "Wiederkehrende Zahlungen"

    def render(self, data: dict) -> RawHtml:
        series = data["recurring"]
        debits = [s for s in series if s["direction"] == "debit"]
        credits = [s for s in series if s["direction"] != "debit"]
        parts = [H.el("h2", self.TITLE)]
        parts.append(self._table(debits, total=True) if debits else H.el("p", "keine Einträge", "empty"))
        parts.append(H.el("h4", "Regelmäßige Einnahmen"))
        parts.append(self._table(credits, total=False) if credits else H.el("p", "keine Einträge", "empty"))
        return H.el("section", H.join(parts), id=self.ID)

    @staticmethod
    def _table(series: list[dict], total: bool) -> RawHtml:
        table = HtmlTable(_HEADERS, numeric=(3, 4, 5, 6, 7))
        for s in series:
            name = [H.el("span", s["counterparty"])]
            if s["via"] is not None:
                name.append(H.el("span", f" über {s['via']}", "small"))
            if s["akte_key"] is not None:
                name.append(H.el("span", f" (Akte: {s['akte_key']})", "small"))
            amount = G.money(s["typical_cents"])
            if s["amount_kind"] == "variable":
                amount = "ca. " + amount
            css = "ended" if s["status"] == "ended" else s["status"] if s["status"] in ("new", "overdue") else None
            table.add_row([H.join(name), s["category"], s["interval_label"], amount,
                           G.money(s["annual_cents"]), G.date(s["first_seen"]), G.date(s["last_seen"]),
                           G.date(s["next_expected"]), H.el("span", s["status_label"], f"badge {s['status']}")],
                          css)
            for step in s["price_steps"]:
                table.add_note_row(RecurringSection._step_text(step))
        if total:
            summe = sum(s["annual_cents"] for s in series if s["status"] != "ended")
            table.add_row(["Summe pro Jahr", "", "", "", G.money(summe), "", "", "", ""], "total")
        return table.render()

    @staticmethod
    def _step_text(step: dict) -> str:
        extra = f"{G.number(step['pct'], 1, signed=True)} %"
        if step["pct_per_year"] is not None:
            extra += f", {G.number(step['pct_per_year'], 1)} % p. a."
        return (f"{G.month(step['date'])}: {G.money(step['old_cents'])} → "
                f"{G.money(step['new_cents'])} ({extra})")
