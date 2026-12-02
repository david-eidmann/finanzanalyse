"""The short form of a paper as the lists of the page show it ('papier', design section 4): a document standing
for its files - tags, Akten and origin kinds over the whole paper, the chunk label (bereich: where the paper
lies, 'offen' while its separator slip is not scanned - the first file of the paper that has one), sender and
date of the document itself, its classification (wichtigkeit, kategorie, unterkategorie and the catalogue title
kategorie_titel - of the document itself), the
deadline state of the paper as PaperDeadline decides it (None for a version: its paper is shown by the main)."""
from __future__ import annotations

import datetime as dt
from pathlib import PurePosixPath

from ..core.money import Money
from ..documents.archive.archived_document import ArchivedDocument
from ..documents.archive.paper_deadline import PaperDeadline
from ..documents.archive.provenance import Provenance
from ..documents.classification.classification_rules import ClassificationRules
from ..documents.filetypes.file_types import FileTypes


class PaperJson:
    def __init__(self, today: dt.date, rules: ClassificationRules | None = None):
        self.today = today
        self.rules = rules

    def category_title(self, main: str, sub: str) -> str | None:
        """'Steuer / Lohnsteuer' from the catalogue; None without a category or without a catalogue"""
        return self.rules.title(main, sub) if self.rules is not None and main else None

    def of(self, doc: ArchivedDocument) -> dict:
        deadline = PaperDeadline.of(doc, self.today)
        kinds = {o.art for m in doc.members for o in m.origins}
        return {"id": doc.sha256, "datum": self.iso(doc.document_date), "eingang": self.iso(doc.received_on),
                "absender": doc.sender, "titel": doc.title, "zusammenfassung": doc.summary,
                "tags": list(doc.paper_tags), "akten": list(doc.paper_akten),
                "betrag_cent": doc.amount_cents, "betrag": self.money(doc.amount_cents), "seiten": doc.pages,
                "endung": self.extension(doc.file_name), "anzahl_fassungen": doc.version_count,
                "ist_fassung": doc.is_version, "hauptdokument": doc.main_sha or None,
                "herkunft": [k for k in Provenance.KINDS if k in kinds],
                "bereich": next((m.chunk_label for m in doc.members if m.chunk_label), ""),
                "status": deadline.state, "naechste_frist": self.iso(deadline.next_date),
                "handlungsbedarf": next((m.action for m in doc.members if m.action), ""),
                "wichtigkeit": doc.importance, "kategorie": doc.category or None,
                "unterkategorie": doc.subcategory or None,
                "kategorie_titel": self.category_title(doc.category, doc.subcategory)}

    def many(self, docs) -> list[dict]:
        return [self.of(d) for d in docs]

    @staticmethod
    def iso(day: dt.date | None) -> str | None:
        return day.isoformat() if day else None

    @staticmethod
    def money(cents: int | None) -> str | None:
        return None if cents is None else Money.format(cents)

    @staticmethod
    def file_kind(file_name: str) -> str:
        """the German label of the file type (FileTypes, the one table); '' for a type the table does not know"""
        return FileTypes.of(file_name).label

    @staticmethod
    def extension(file_name: str) -> str:
        return PurePosixPath(file_name).suffix.lower().lstrip(".")
