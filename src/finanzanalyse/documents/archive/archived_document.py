"""One document as the archive index knows it (table document plus its tags, Akten, references)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .reference import Reference


@dataclass(frozen=True)
class ArchivedDocument:
    DONE_TAG = "erledigt"      # closes frist and handlungsbedarf (and faellig)
    PAID_TAG = "bezahlt"       # closes faellig

    sha256: str
    path: str                  # 'dokumente/<jahr>/<datei>', relative to the data dir
    original_name: str
    received_on: dt.date
    document_date: dt.date | None
    sender: str
    title: str
    summary: str
    amount_cents: int | None
    due_date: dt.date | None
    deadline: dt.date | None
    deadline_text: str
    action: str
    pages: int | None
    size_bytes: int
    local_only: bool
    transcription_source: str
    transcription_model: str
    tags: tuple[str, ...]      # spellings as in the sidecar, in sidecar order
    tag_keys: tuple[str, ...]  # same order
    akten: tuple[str, ...]
    references: tuple[Reference, ...]

    @property
    def file_name(self) -> str:
        return self.path.rsplit("/", 1)[-1]

    @property
    def date(self) -> dt.date:
        """document date, else intake date"""
        return self.document_date or self.received_on

    def line(self) -> str:
        """one line for lists: id prefix, date, sender - title, tags"""
        head = " - ".join(t for t in (self.sender, self.title) if t) or self.original_name
        tags = f"  [{', '.join(self.tags)}]" if self.tags else ""
        return f"{self.sha256[:8]}  {self.date:%d.%m.%Y}  {head}{tags}"

    def has_tag(self, key: str) -> bool:
        return key in self.tag_keys

    def to_dict(self) -> dict:
        iso = lambda d: d.isoformat() if d else None
        return {"id": self.sha256, "pfad": self.path, "datei": self.file_name, "original": self.original_name,
                "eingang": iso(self.received_on), "datum": iso(self.document_date), "absender": self.sender,
                "titel": self.title, "zusammenfassung": self.summary, "betrag_cent": self.amount_cents,
                "faellig": iso(self.due_date), "frist": iso(self.deadline), "frist_text": self.deadline_text,
                "handlungsbedarf": self.action, "seiten": self.pages, "groesse": self.size_bytes,
                "nur_lokal": self.local_only, "quelle": self.transcription_source,
                "modell": self.transcription_model, "tags": list(self.tags), "akten": list(self.akten),
                "referenzen": [r.to_dict() for r in self.references]}
