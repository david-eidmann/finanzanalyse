"""The TOML header of a sidecar: everything known about one archived document (design: the sidecar
is the truth). Immutable; change a copy with replace(...). Strict reading and canonical writing
live in SidecarHeaderCodec."""
from __future__ import annotations

import dataclasses
import datetime as dt
from dataclasses import dataclass

from ..documents_error import DocumentsError
from .provenance import Provenance
from .reference import Reference
from .transcription_info import TranscriptionInfo


@dataclass(frozen=True, kw_only=True)
class DocumentHeader:
    id: str                                   # sha256 of the original, 64 hex
    original: str                             # file name as delivered
    eingang: dt.date                          # intake date
    transkription: TranscriptionInfo
    datum: dt.date | None = None              # document date, None = unknown
    absender: str = ""
    titel: str = ""
    zusammenfassung: str = ""
    tags: tuple[str, ...] = ()
    akten: tuple[str, ...] = ()
    bereich: str = ""                         # chunk label: abbreviation of the separator slip ('V1'), "" = none
    bereich_text: str = ""                    # the slip's text ('Vogler Ordner'), as written
    bereich_offen: bool = False               # from a scan stack whose separator is not scanned yet
    betrag_cent: int | None = None
    faellig: dt.date | None = None            # payment due
    frist: dt.date | None = None              # deadline for an action
    frist_text: str = ""
    handlungsbedarf: str = ""                 # "" = nothing to do
    referenzen: tuple[Reference, ...] = ()
    seiten: int | None = None
    scan_hinweis: str = ""                    # scan stack: pages missing, grouping uncertain ("" = none)
    nur_lokal: bool = False                   # never send this file to the API
    textabdruck: str = ""                     # TextFingerprint of the local text layer, "" = none
    fassung_von: str = ""                     # id of the main document this file is a further version of
    nicht_fassung_von: tuple[str, ...] = ()   # ids Gunnar decided are not the same paper
    herkunft: tuple[Provenance, ...] = ()     # where the file was found, oldest first
    kommentare: tuple[str, ...] = ()          # '# ...' lines from a hand edit, kept at the top of the header

    def __post_init__(self):
        if self.bereich_offen and (self.bereich.strip() or self.bereich_text.strip()):
            raise DocumentsError(f"{self.original}: Bereich offen und zugleich Bereich {self.bereich!r} - "
                                 "offen heißt: der Trennzettel ist noch nicht gescannt")

    def replace(self, **changes) -> "DocumentHeader":
        for key in ("tags", "akten", "referenzen", "nicht_fassung_von", "herkunft", "kommentare"):
            if key in changes:
                changes[key] = tuple(changes[key])
        return dataclasses.replace(self, **changes)

    def with_provenance(self, p: Provenance) -> "DocumentHeader":
        """p appended to herkunft; this same object when an entry for the same place exists"""
        if any(known.same_place(p) for known in self.herkunft):
            return self
        return self.replace(herkunft=(*self.herkunft, p))

    @property
    def hash8(self) -> str:
        return self.id[:8]

    @property
    def name_date(self) -> dt.date:
        """the date of the stored name and year folder: document date, else intake date"""
        return self.datum or self.eingang
