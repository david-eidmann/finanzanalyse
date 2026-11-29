"""Category report: what the numbers do not contain - the pots of CategoryOutside next to the category,
for the same periods, without an estimated share."""
from __future__ import annotations

from .german_format import GermanFormat as G
from .html_table import HtmlTable
from .html_text import HtmlText as H
from .raw_html import RawHtml


class CategoryOutsideSection:
    def render(self, data: dict) -> RawHtml:
        out, name = data["outside"], data["category"]["name"]
        periods = out["periods"]
        parts = [H.el("h2", "Nicht enthalten"),
                 H.el("p", f"Die Zahlen oben enthalten nur Buchungen, die eine Regel oder du der Kategorie {name} "
                           f"zugeordnet hast. Ein Teil der Ausgaben steckt in Buchungen, deren Zweck die Daten nicht "
                           f"zeigen. Die Tabelle nennt diese Töpfe für dieselben Zeiträume; welcher Anteil davon zu "
                           f"{name} gehört, steht nicht in den Daten.")]
        table = HtmlTable(["", *periods], numeric=tuple(range(1, len(periods) + 1)))
        table.add_row([name, *(G.money(out["category"][p]) for p in periods)], "total")
        for row in out["rows"]:
            if row["missing"]:
                table.add_row([row["label"], *(G.UNKNOWN for _ in periods)])
                table.add_note_row(row["missing"])
                continue
            table.add_row([row["label"], *(G.money(row["values"][p]) for p in periods)])
            for part in row["parts"]:
                table.add_row([H.el("span", f"davon {part['label']}", "small"),
                               *(H.el("span", G.money(part["values"][p]), "small") for p in periods)])
            table.add_note_row(row["note"])
        parts.append(table.render())
        parts.append(H.el("ul", H.join(H.el("li", n) for n in (
            "Beträge sind Abgänge abzüglich Gutschriften im selben Topf, bei „Unklar“ nur Abgänge.",
            "Zahlungen von Konten, die nicht importiert sind (andere Bank, Karte eines anderen Kontos), fehlen ganz.",
            "Die Töpfe überschneiden sich nicht mit der Kategorie: jede Buchung hat genau eine Kategorie."))))
        return H.el("section", H.join(parts), id="nicht-enthalten")
