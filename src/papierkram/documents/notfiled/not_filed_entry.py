"""One source place on the list 'nicht aufgenommen': where it was found (Provenance), what it is
(name, size, type, sha256 when it was read) and why it is not in the archive (NotFiledReason plus the
run's own German text). The read side (NotFiledListing) adds when it was seen, how many real runs saw
it and what the API calls for its content cost (document_paid_failure).

The factories build an entry with one call:
- of(provenance, reason, text, name=..., sha256=..., size_bytes=...): any source - a file that was
  planned or staged, a mail attachment that was never extracted (Provenance.mail from the index hit;
  name and size from the index);
- of_path(provenance, path, reason, text, sha256=...): a file on disk, its size from stat();
- folder(path, reason, text): a left-out folder (file_type 'ordner', the file count in the text)."""
from __future__ import annotations

import dataclasses
import datetime as dt
from decimal import Decimal
from pathlib import Path, PurePath

from ..archive.provenance import Provenance
from ..documents_error import DocumentsError
from .not_filed_key import NotFiledKey
from .not_filed_reason import NotFiledReason


@dataclasses.dataclass(frozen=True)
class NotFiledEntry:
    FOLDER = "ordner"

    source_key: str
    sha256: str                         # '' = not read (left out, never extracted, unreadable)
    name: str
    size_bytes: int | None
    file_type: str                      # lower-case extension ('.xlsx', '' without one) or FOLDER
    reason: NotFiledReason
    reason_text: str
    provenance: Provenance
    # read side (NotFiledListing)
    first_seen: dt.date | None = None
    last_seen: dt.date | None = None
    tries: int = 0                      # real runs that saw it unarchived
    paid_calls: int = 0                 # API calls paid for its content (document_paid_failure)
    paid_usd: Decimal | None = None

    # --- construction --------------------------------------------------------------------------------
    @classmethod
    def of(cls, provenance: Provenance, reason: NotFiledReason, reason_text: str, *, name: str = "",
           sha256: str = "", size_bytes: int | None = None, file_type: str | None = None,
           same_name_index: int = 1, path: Path | None = None) -> "NotFiledEntry":
        """name: default the attachment name (mail) or the last part of the path; file_type: default the
        name's extension; same_name_index, path: see NotFiledKey"""
        name = name or cls.natural_name(provenance)
        return cls(NotFiledKey.of(provenance, same_name_index, path), sha256 or "", name, size_bytes,
                   cls.extension(name) if file_type is None else file_type, reason, reason_text, provenance)

    @classmethod
    def of_path(cls, provenance: Provenance | None, path: Path, reason: NotFiledReason, reason_text: str, *,
                name: str = "", sha256: str = "", same_name_index: int = 1) -> "NotFiledEntry":
        """a file on disk (planned or staged): its size from stat() (None when that fails); name: default
        from the provenance (a staged mail file keeps the attachment's name); provenance None: the
        path (place)"""
        try:
            size = Path(path).stat().st_size
        except OSError:
            size = None
        return cls.of(provenance or cls.place(path), reason, reason_text, name=name, sha256=sha256, size_bytes=size,
                      same_name_index=same_name_index, path=Path(path))

    @classmethod
    def folder(cls, path: Path, reason: NotFiledReason, reason_text: str,
               provenance: Provenance | None = None) -> "NotFiledEntry":
        """a left-out folder, one entry for all its files (provenance: default the path, place())"""
        return cls.of(provenance or cls.place(path), reason, reason_text, name=Path(path).name or str(path),
                      file_type=cls.FOLDER, path=Path(path))

    @staticmethod
    def place(path: Path) -> Provenance:
        """Provenance.file of a path - without the modification time when it cannot be read (a file
        that is gone, a folder that cannot be listed)"""
        try:
            return Provenance.file(Path(path))
        except DocumentsError:
            return Provenance(Provenance.FILE, pfad=str(Path(path).absolute()))

    @staticmethod
    def natural_name(provenance: Provenance) -> str:
        if provenance.art == Provenance.MAIL:
            return provenance.anhang
        return PurePath(provenance.pfad).name or provenance.pfad

    @staticmethod
    def extension(name: str) -> str:
        return PurePath(name).suffix.lower()

    # --- reading -------------------------------------------------------------------------------------
    @property
    def kind(self) -> str:
        return self.reason.kind

    @property
    def failed(self) -> bool:
        return self.kind == NotFiledReason.FAILED

    @property
    def handle(self) -> str:
        """the handle of its place (NotFiledKey.handle; JSON 'eintrag')"""
        return NotFiledKey.handle(self.source_key)

    def where(self) -> str:
        """where it was found, one German line"""
        return self.provenance.line()

    def to_dict(self) -> dict:
        day = lambda d: d.isoformat() if d else None
        return {"schluessel": self.source_key, "eintrag": self.handle, "id": self.sha256 or None, "name": self.name,
                "groesse": self.size_bytes, "typ": self.file_type, "art": self.kind, "grund": self.reason.code,
                "grund_text": self.reason.label, "text": self.reason_text, "herkunft": self.provenance.to_dict(),
                "zuerst_gesehen": day(self.first_seen), "zuletzt_gesehen": day(self.last_seen),
                "versuche": self.tries, "bezahlt_aufrufe": self.paid_calls,
                "bezahlt_usd": str(self.paid_usd) if self.paid_usd is not None else None}
