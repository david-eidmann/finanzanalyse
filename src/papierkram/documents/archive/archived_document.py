"""One document as the archive index knows it (table document plus its tags, Akten, references,
origins and 'not the same paper' decisions), and its place in a version group as the index derives it:
main_sha is set only for a valid version (fassung_von names a document of the index that is itself
no version) - such a document is hidden in lists, search and deadlines; version_count is the number
of valid versions of a main document, version_files those versions (ArchiveRepository fills them).

A link is a pointer only: every file keeps its own tags, Akten and deadlines. What a list shows for
the paper is computed here and in DeadlineList: paper_tags / paper_akten are the union over the main
and its versions (search, filters, the list line); state tags (erledigt, bezahlt) stay per file -
has_tag asks this file only."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from .provenance import Provenance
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
    origins: tuple[Provenance, ...] = ()     # [[herkunft]], sidecar order
    text_fingerprint: str = ""               # textabdruck, "" = none
    version_of: str = ""                     # fassung_von as the sidecar says (may point nowhere)
    not_version_of: tuple[str, ...] = ()     # nicht_fassung_von
    main_sha: str = ""                       # the main document of a valid version, "" = shown on its own
    version_count: int = 0                   # valid versions of this (main) document
    version_files: tuple["ArchivedDocument", ...] = field(default=(), repr=False)   # those versions
    chunk: str = ""                          # bereich: abbreviation of the separator slip, "" = none
    chunk_text: str = ""                     # bereich_text
    chunk_open: bool = False                 # bereich_offen: separator not scanned yet
    scan_note: str = ""                      # scan_hinweis
    importance: int | None = None            # wichtigkeit 1..10, None = not classified
    category: str = ""                       # kategorie key (regeln/einstufung.toml)
    subcategory: str = ""                    # unterkategorie key
    classification_source: str = ""          # [einstufung] quelle: api | geschaetzt | "" (none / hand only)
    classification_hand: tuple[str, ...] = ()  # classification fields set by hand

    @property
    def is_version(self) -> bool:
        """a valid version: the paper is shown through its main document"""
        return bool(self.main_sha)

    @property
    def file_name(self) -> str:
        return self.path.rsplit("/", 1)[-1]

    @property
    def date(self) -> dt.date:
        """document date, else intake date"""
        return self.document_date or self.received_on

    @property
    def members(self) -> tuple["ArchivedDocument", ...]:
        """the files of this paper: this one and its versions (a main first)"""
        return (self, *self.version_files)

    @property
    def paper_tags(self) -> tuple[str, ...]:
        """tags of every file of the paper, once per key, the main's spelling first"""
        first: dict[str, str] = {}
        for d in self.members:
            for tag, key in zip(d.tags, d.tag_keys):
                first.setdefault(key, tag)
        return tuple(first.values())

    @property
    def paper_tag_keys(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(k for d in self.members for k in d.tag_keys))

    @property
    def paper_akten(self) -> tuple[str, ...]:
        """Akten of every file of the paper"""
        return tuple(dict.fromkeys(a for d in self.members for a in d.akten))

    def line(self) -> str:
        """one line for lists: id prefix, date, sender - title, tags (of the whole paper), chunk label"""
        head = " - ".join(t for t in (self.sender, self.title) if t) or self.original_name
        tags = f"  [{', '.join(self.paper_tags)}]" if self.paper_tags else ""
        chunk = f"  (Bereich {self.chunk_label})" if self.chunk_label else ""
        return f"{self.sha256[:8]}  {self.date:%d.%m.%Y}  {head}{tags}{chunk}{self.versions_note()}"

    @property
    def chunk_label(self) -> str:
        """'V1', 'V1 Vogler Ordner', 'offen' (separator not scanned yet) or "" (no label)"""
        if self.chunk_open:
            return "offen"
        return " ".join(t for t in (self.chunk, self.chunk_text) if t)

    def versions_note(self) -> str:
        """' (+1 Fassung)' on a main document, ' (Fassung von 1a2b3c4d)' on a version, else """""
        if self.main_sha:
            return f" (Fassung von {self.main_sha[:8]})"
        if self.version_count:
            return f" (+{self.version_count} {'Fassung' if self.version_count == 1 else 'Fassungen'})"
        return ""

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
                "referenzen": [r.to_dict() for r in self.references],
                "herkunft": [p.to_dict() for p in self.origins], "textabdruck": self.text_fingerprint,
                "fassung_von": self.version_of, "nicht_fassung_von": list(self.not_version_of),
                "hauptdokument": self.main_sha or None, "anzahl_fassungen": self.version_count,
                "papier_tags": list(self.paper_tags), "papier_akten": list(self.paper_akten),
                "bereich": self.chunk, "bereich_text": self.chunk_text, "bereich_offen": self.chunk_open,
                "scan_hinweis": self.scan_note, "wichtigkeit": self.importance, "kategorie": self.category,
                "unterkategorie": self.subcategory, "einstufung": self.classification_source,
                "einstufung_hand": list(self.classification_hand)}
