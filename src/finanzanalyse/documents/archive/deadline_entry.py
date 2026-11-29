"""One line of the deadline list: a document, what is due (frist, faellig or handlungsbedarf
without a date), until when, and whether it is closed or overdue. Closed means not open: tag
erledigt/bezahlt, or the date lies before the intake day (before_intake: already history when the
document was filed)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .archived_document import ArchivedDocument


@dataclass(frozen=True)
class DeadlineEntry:
    KIND_LABELS = {"frist": "Frist", "faellig": "fällig", "handlungsbedarf": "zu tun"}

    document: ArchivedDocument
    kind: str
    date: dt.date | None
    text: str
    closed: bool
    overdue: bool
    before_intake: bool = False

    def to_dict(self) -> dict:
        return {"id": self.document.sha256, "datei": self.document.file_name, "art": self.kind,
                "datum": self.date.isoformat() if self.date else None, "text": self.text,
                "erledigt": self.closed, "vor_eingang": self.before_intake, "ueberfaellig": self.overdue,
                "titel": self.document.title, "absender": self.document.sender,
                "betrag_cent": self.document.amount_cents}
