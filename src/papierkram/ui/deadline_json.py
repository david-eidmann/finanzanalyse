"""One entry of the deadline list as JSON (/api/fristen, the 'zu tun' of the overview, a document's entries):
exactly the DeadlineEntry that 'papierkram dokumente fristen' prints - 'id' is the file that carries it, 'papier' the
main document its paper is shown by, 'status' the German state text of DeadlineEntry."""
from __future__ import annotations

from ..documents.archive.deadline_entry import DeadlineEntry
from .paper_json import PaperJson


class DeadlineJson:
    @staticmethod
    def of(entry: DeadlineEntry) -> dict:
        doc = entry.document
        return {"id": doc.sha256, "papier": doc.main_sha or doc.sha256, "art": entry.kind,
                "art_text": DeadlineEntry.KIND_LABELS[entry.kind], "datum": PaperJson.iso(entry.date),
                "text": entry.text, "status": entry.state, "ueberfaellig": entry.overdue, "titel": doc.title,
                "absender": doc.sender, "betrag_cent": doc.amount_cents, "betrag": PaperJson.money(doc.amount_cents),
                "hauptdokument": doc.main_sha or None, "fassungen_hinweis": doc.versions_note().strip()}

    @classmethod
    def many(cls, entries) -> list[dict]:
        return [cls.of(e) for e in entries]

    @staticmethod
    def counts(entries) -> dict:
        """offen: the open entries (overdue ones included, as the list's state filter), ueberfaellig: those overdue"""
        open_ = [e for e in entries if not e.closed]
        return {"offen": len(open_), "ueberfaellig": sum(1 for e in open_ if e.overdue)}
