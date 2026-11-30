"""A file the mail module extracted to <data_dir>/inbox/mail/<id>/ with its JSON sidecar
'<file>.json' (docs/mail.md: index_id, date, subject, original_name, sha256, ...). Supplies hints
(date, a title, the subject) for the intake; the intake removes the JSON (and the folder once it
is empty) after the file itself left the inbox."""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path

from ..core.file_hash import FileHash
from .archive.provenance import Provenance
from .documents_error import DocumentsError


@dataclass(frozen=True)
class MailInboxItem:
    JSON_SUFFIX = ".json"

    file: Path
    sidecar: Path
    date: dt.date | None
    subject: str | None
    original_name: str | None
    message_id: str = ""             # Message-ID without <> (mail index message_key); "" in older JSON files
    sender: str = ""                 # 'Name <adresse>' as the mail module wrote it ('from')
    index_id: int | None = None      # numeric id in the mail index
    content_type: str = ""           # MIME type of the attachment as the mail named it ("" if unknown)

    @classmethod
    def sidecar_of(cls, file: Path) -> Path:
        return file.with_name(file.name + cls.JSON_SUFFIX)

    @classmethod
    def locate(cls, mail_inbox: Path, ref: str) -> Path:
        """ref: a path, '<id>/<file>' below inbox/mail, or '<id>' when that folder holds exactly one
        document besides message.eml"""
        candidate = Path(ref)
        if candidate.is_file():
            return candidate
        candidate = mail_inbox / ref
        if candidate.is_file():
            return candidate
        if candidate.is_dir():
            files = [p for p in sorted(candidate.iterdir())
                     if p.is_file() and p.suffix.lower() not in (cls.JSON_SUFFIX, ".eml")]
            if len(files) == 1:
                return files[0]
            names = ", ".join(p.name for p in files) or "keine"
            raise DocumentsError(f"{candidate}: {len(files)} Anhänge ({names}) - '<ID>/<Datei>' angeben")
        raise DocumentsError(f"{ref}: weder Datei noch Eintrag unter {mail_inbox}")

    @classmethod
    def load(cls, file: Path) -> "MailInboxItem":
        sidecar = cls.sidecar_of(file)
        if not sidecar.is_file():
            raise DocumentsError(f"{file}: keine Begleitdatei {sidecar.name} vom Mail-Modul "
                                 "(ohne --from-inbox einsortieren)")
        try:
            data = json.loads(sidecar.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            raise DocumentsError(f"{sidecar}: kein gültiges JSON ({e})") from None
        if not isinstance(data, dict):
            raise DocumentsError(f"{sidecar}: JSON-Objekt erwartet")
        expected = data.get("sha256")
        if expected and FileHash.sha256(file) != expected:
            raise DocumentsError(f"{file}: Inhalt passt nicht zum sha256 in {sidecar.name}")
        index_id = data.get("index_id")
        if index_id is not None and (type(index_id) is not int or index_id < 0):
            raise DocumentsError(f"{sidecar}: index_id {index_id!r} ist keine Mail-Nummer")
        return cls(file, sidecar, cls._date(data.get("date"), sidecar), data.get("subject") or None,
                   data.get("original_name") or None, message_id=cls._text(data, "message_id", sidecar),
                   sender=cls._text(data, "from", sidecar), index_id=index_id,
                   content_type=cls._text(data, "content_type", sidecar))

    @staticmethod
    def _text(data: dict, key: str, sidecar: Path) -> str:
        value = data.get(key)
        if value is None:
            return ""
        if not isinstance(value, str):
            raise DocumentsError(f"{sidecar}: {key} {value!r} ist kein Text")
        return value.strip()

    @staticmethod
    def _date(value, sidecar: Path) -> dt.date | None:
        if not value:
            return None
        try:
            return dt.date.fromisoformat(str(value)[:10])
        except ValueError:
            raise DocumentsError(f"{sidecar}: date {value!r} ist kein Datum") from None

    def title_hint(self) -> str | None:
        """the attachment's own name (without extension) if it says something, else the subject"""
        stem = Path(self.original_name).stem if self.original_name else ""
        stem = stem.replace("_", " ").strip()
        if any(c.isalpha() for c in stem):
            return stem
        return (self.subject or "").strip() or None

    def note(self) -> str | None:
        """for the transcription: where the file came from"""
        return f"Anhang der Mail mit dem Betreff „{self.subject}“" if self.subject else None

    def provenance(self) -> Provenance:
        """the mail this file came from, for [[herkunft]] (anhang: the name in the mail, else the file's)"""
        return Provenance.mail(datum=self.date, absender=self.sender, betreff=self.subject or "",
                               anhang=self.original_name or self.file.name, message_id=self.message_id,
                               mail_id=self.index_id)

    def remove(self) -> None:
        """after the file left the inbox: drop its sidecar, and the mail folder once it is empty
        (message.eml stays until Gunnar files or deletes it)"""
        self.sidecar.unlink(missing_ok=True)
        folder = self.file.parent
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
