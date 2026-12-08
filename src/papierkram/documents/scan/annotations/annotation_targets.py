"""Where a mark sits now, for the lists and the agent: the page (feed number, page of the feed, reference, its
status in the page accounting) or the document (the one that holds the marked first page now: number, title)."""
from __future__ import annotations

from ..grouping.page_accounting import PageAccounting
from .annotation import Annotation


class AnnotationTargets:
    def __init__(self, places, plan, accounting: PageAccounting):
        self.plan = plan
        self.accounting = accounting
        self.by_ref = {p.ref: p for p in places}
        self.first = {}
        for p in places:
            self.first.setdefault(p.record.hash, p)

    def place(self, a: Annotation):
        place = self.by_ref.get(a.ref)
        return place if place is not None and place.record.hash == a.page else self.first.get(a.page)

    def describe(self, a: Annotation) -> dict:
        place = self.place(a)
        if place is None:
            return {"bekannt": False}
        docs = self.plan.documents_of(a.page)
        doc = docs[0] if docs else None
        status = self.accounting.status(a.page)
        found = {"bekannt": True, "ref": place.ref, "stapel": place.feed.nr, "stapel_datei": place.feed.name,
                 "seite": place.number, "status": status.label if status else "",
                 "dokument": doc.nr if doc else None, "titel": doc.title if doc else ""}
        if a.target == "dokument" and a.document is not None and doc is not None and doc.nr != a.document:
            found["hinweis"] = f"markiert als D{a.document}, die Seite steht jetzt in D{doc.nr}"
        return found

    def line(self, a: Annotation) -> str:
        """one line of the work list: id, state, mark, where, what was done"""
        text = f"{a.id} {a.state}: {a.what()} - {self.where(a)}"
        if a.step:
            text += f" -> {a.step}"
        if a.note:
            text += f" (Notiz: {a.note})"
        return text

    def where(self, a: Annotation) -> str:
        d = self.describe(a)
        if not d["bekannt"]:
            return f"Seite {a.ref or a.page[:12]} (nicht mehr im Seitenspeicher)"
        if a.target == "dokument":
            doc = (f"D{d['dokument']}" + (f" „{d['titel']}“" if d["titel"] else "")) if d["dokument"] else ""
            text = f"Dokument {doc or '(keins mehr)'} (erste Seite {d['ref']})"
        else:
            title = f", „{d['titel']}“" if d["dokument"] and d["titel"] else ""
            text = f"Seite {d['ref']} (Stapel {d['stapel']}, Seite {d['seite']}; {d['status'] or '?'}{title})"
        return text + (f" - {d['hinweis']}" if d.get("hinweis") else "")
