"""The criteria of a paper list that SQL can decide (ArchiveRepository.paper_ids, dated_papers,
PaperQuery). Paper semantics as everywhere in the archive (a link is a pointer only): tags, Akte,
origin, deadline and action count for the paper when any of its files has them; sender and date are
the main document's.

- tag_groups: as TagFilter.groups() - per group at least one of its keys (AND between groups);
- akte: an Akte key;
- sender_key: a SenderKey.of() value - papers whose main sender has exactly this key;
- date_from / date_to: the paper date coalesce(datum, eingang) of the main, both ends included;
- origin: 'mail', 'datei', 'eingang' (a file of the paper was found there) or 'ohne' (no file of the
  paper has a recorded origin);
- has_deadline: a file of the paper has a frist or a faellig;
- needs_action: a file of the paper has a handlungsbedarf;
- chunk: a file of the paper has this chunk label abbreviation (bereich; trimmed, case-insensitive);
- chunk_open: a file of the paper is open (bereich_offen: its separator slip is not scanned yet);
- importance_from: a file of the paper has wichtigkeit >= this (1..10);
- category: 'kategorie' or 'kategorie/unterkategorie' (keys of regeln/einstufung.toml) of a file of the paper;
- trait: a quality measure 'measure:segment' of PaperTraits (e.g. 'abschrift:kopf'), decided on the paper's main
  document like sender and date (the overview counts the same SQL).
Empty values ("", None, False, ()) do not filter. Open/overdue/done is no SQL criterion: DeadlineList
decides it (PaperQuery's state)."""
from __future__ import annotations

import dataclasses
import datetime as dt
from dataclasses import dataclass

from ..documents_error import DocumentsError
from .paper_traits import PaperTraits
from .provenance import Provenance


@dataclass(frozen=True)
class PaperFilter:
    NO_ORIGIN = "ohne"
    ORIGINS = (*Provenance.KINDS, NO_ORIGIN)

    tag_groups: tuple[frozenset[str], ...] = ()
    akte: str = ""
    sender_key: str = ""
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    origin: str = ""
    has_deadline: bool = False
    needs_action: bool = False
    chunk: str = ""
    chunk_open: bool = False
    importance_from: int | None = None
    category: str = ""
    trait: str = ""

    def __post_init__(self):
        if self.origin and self.origin not in self.ORIGINS:
            raise DocumentsError(f"Herkunft {self.origin!r} unbekannt (erlaubt: {', '.join(self.ORIGINS)})")
        if self.date_from is not None and self.date_to is not None and self.date_from > self.date_to:
            raise DocumentsError(f"Zeitraum {self.date_from:%d.%m.%Y} bis {self.date_to:%d.%m.%Y} ist leer "
                                 "(von liegt nach bis)")
        object.__setattr__(self, "tag_groups", tuple(frozenset(g) for g in self.tag_groups))
        object.__setattr__(self, "chunk", (self.chunk or "").strip())
        object.__setattr__(self, "category", (self.category or "").strip().casefold())
        object.__setattr__(self, "trait", (self.trait or "").strip())
        if self.trait:
            PaperTraits().parse(self.trait)
        if self.importance_from is not None and not 1 <= self.importance_from <= 10:
            raise DocumentsError(f"Wichtigkeit ab {self.importance_from}: 1 bis 10 erwartet")

    def __bool__(self) -> bool:
        """filters anything"""
        return self != PaperFilter()

    def with_tag_groups(self, groups) -> "PaperFilter":
        """this filter with more tag groups (AND)"""
        return dataclasses.replace(self, tag_groups=(*self.tag_groups, *groups))
