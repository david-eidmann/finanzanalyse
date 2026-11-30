"""One line of the deadline list: a document, what is due (frist, faellig or handlungsbedarf
without a date), until when, and its state:
- erledigt: Gunnar ticked it off (tag erledigt, for a payment also bezahlt) - only he does that;
- bei Eingang verstrichen: the date lay more than DeadlineList.INTAKE_GRACE_DAYS before the intake
  day (old paperwork filed later) - history, not open, but never 'erledigt';
- überfällig: open and the date has passed;
- offen.
closed = not open (erledigt or bei Eingang verstrichen)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .archived_document import ArchivedDocument


@dataclass(frozen=True)
class DeadlineEntry:
    KIND_LABELS = {"frist": "Frist", "faellig": "fällig", "handlungsbedarf": "zu tun"}
    DONE, LAPSED, OVERDUE, OPEN = "erledigt", "bei Eingang verstrichen", "überfällig", "offen"

    document: ArchivedDocument
    kind: str
    date: dt.date | None
    text: str
    done: bool                   # ticked off by Gunnar
    overdue: bool
    lapsed: bool = False         # already long past when the document came in

    @property
    def closed(self) -> bool:
        return self.done or self.lapsed

    @property
    def state(self) -> str:
        if self.done:
            return self.DONE
        if self.lapsed:
            return self.LAPSED
        return self.OVERDUE if self.overdue else self.OPEN

    def to_dict(self) -> dict:
        return {"id": self.document.sha256, "datei": self.document.file_name, "art": self.kind,
                "datum": self.date.isoformat() if self.date else None, "text": self.text,
                "status": self.state, "erledigt": self.done, "bei_eingang_verstrichen": self.lapsed,
                "ueberfaellig": self.overdue, "titel": self.document.title, "absender": self.document.sender,
                "betrag_cent": self.document.amount_cents, "hauptdokument": self.document.main_sha or None}
