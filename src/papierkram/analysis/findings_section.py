"""Section 1: findings as cards."""
from __future__ import annotations

from .german_format import GermanFormat as G
from .html_table import HtmlTable
from .html_text import HtmlText as H
from .raw_html import RawHtml


class FindingsSection:
    ID = "auffaelligkeiten"
    TITLE = "Auffälligkeiten"

    def render(self, data: dict) -> RawHtml:
        findings = data["findings"]
        open_ones = [f for f in findings if f["decision"] is None]
        decided = [f for f in findings if f["decision"] is not None]
        body = [self._card(rank, f) for rank, f in enumerate(open_ones + decided, 1)]
        if not body:
            body = [H.el("p", "keine Einträge", "empty")]
        return H.el("section", H.join([H.el("h2", self.TITLE)] + body), id=self.ID)

    @staticmethod
    def _confidence(confidence: float) -> str:
        word = "sicher" if confidence >= 0.8 else "wahrscheinlich" if confidence >= 0.5 else "unsicher"
        return f"{word} ({G.percent(confidence)})"

    def _card(self, rank: int, f: dict) -> RawHtml:
        head = [H.el("span", f"{rank}.", "rank"), H.el("span", f["kind_label"], "badge"),
                H.el("h3", f["title"])]
        if f["decision"] is not None:
            head.append(H.el("span", f"Entscheidung: {f['decision']}", "badge ok"))
        effect = self._confidence(f["confidence"])
        if f["annual_effect_cents"] is not None:
            effect = f"≈ {G.money(f['annual_effect_cents'])} pro Jahr · {effect}"
        parts = [H.el("header", H.join(head)), H.el("p", effect, "effect"),
                 H.el("p", f["detail"]), H.el("p", f["action"], "action")]
        meta = []
        if f["counterparty"] is not None:
            meta.append(H.el("span", f["counterparty"], "small"))
        if f["akte_key"] is not None:
            meta.append(H.el("span", f"Akte: {f['akte_key']}", "small"))
        if meta:
            parts.append(H.el("div", H.join(meta), "meta"))
        parts.append(self._evidence(f))
        parts.append(H.el("p", H.join([H.el("code", f"papierkram findings {f['key']}")]), "small"))
        return H.el("article", H.join(parts), "card decided" if f["decision"] is not None else "card")

    @staticmethod
    def _evidence(f: dict) -> RawHtml:
        rows = f["evidence"]
        if not rows:
            return RawHtml("")
        table = HtmlTable(["Datum", "Betrag", "Konto", "Gegenpartei", "Verwendungszweck"], numeric=(1,))
        for e in rows:
            amount = H.el("span", G.money(e["amount_cents"]), "credit" if e["amount_cents"] > 0 else None)
            table.add_row([G.date(e["date"]), amount, e["account"], e["counterparty"], e["purpose"]])
        parts = [H.el("summary", f"Belege ({f['evidence_total']})"), table.render()]
        missing = f["evidence_total"] - len(rows)
        if missing > 0:
            parts.append(H.el("p", f"… und {missing} weitere", "small"))
        return H.el("details", H.join(parts))
