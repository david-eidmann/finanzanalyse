"""Section 3: insurance overview."""
from __future__ import annotations

from .german_format import GermanFormat as G
from .html_table import HtmlTable
from .html_text import HtmlText as H
from .raw_html import RawHtml


class InsuranceSection:
    ID = "versicherungen"
    TITLE = "Versicherungen"

    def render(self, data: dict) -> RawHtml:
        ins = data["insurance"]
        parts = [H.el("h2", self.TITLE)]
        contracts = ins["contracts"]
        if contracts:
            table = HtmlTable(["Vertrag", "Art", "Intervall", "pro Jahr", "zuletzt bezahlt", "Status",
                               "Frist", "Hinweis"], numeric=(3, 4))
            for c in contracts:
                name = [H.el("span", c["name"])]
                if c["akte_key"] is not None:
                    name.append(H.el("span", f" (Akte: {c['akte_key']})", "small"))
                deadline = ""
                if c["deadline"] is not None:
                    text = G.date(c["deadline"])
                    if c["deadline_text"] is not None:
                        text += f": {c['deadline_text']}"
                    deadline = H.el("span", text, "badge deadline")
                table.add_row([H.join(name), c["kind_label"], c["interval_label"],
                               G.money(c["annual_cents"]), G.date(c["last_paid"]), c["status_label"],
                               deadline, "" if c["note"] is None else c["note"]],
                              "alert" if c["deadline"] is not None else None)
            table.add_row(["Summe pro Jahr", "", "", G.money(ins["annual_total_cents"]), "", "", "", ""],
                          "total")
            parts.append(table.render())
        else:
            parts.append(H.el("p", "keine Einträge", "empty"))
        parts.append(H.el("h4", "Checkliste"))
        if ins["checklist"]:
            check = HtmlTable(["Absicherung", "Status", "Quelle"])
            for item in ins["checklist"]:
                check.add_row([item["label"], H.el("span", item["status"], "badge"), item["source"]])
            parts.append(check.render())
        else:
            parts.append(H.el("p", "keine Einträge", "empty"))
        parts.append(H.el("p", ins["note"], "small"))
        return H.el("section", H.join(parts), id=self.ID)
