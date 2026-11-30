"""Where an archived file was found ('[[herkunft]]' in the sidecar): a mail attachment, a file taken
from a path outside the drop zone, or a file from the drop zone daten/inbox/dokumente/. A document
found again at another place gets one more entry; the same place is recorded once (same_place).

Provenance.file / Provenance.inbox only read the file's stat(): the file is never opened or changed."""
from __future__ import annotations

import datetime as dt
import os
from dataclasses import dataclass
from pathlib import Path

from ..documents_error import DocumentsError


@dataclass(frozen=True)
class Provenance:
    MAIL, FILE, INBOX = "mail", "datei", "eingang"
    KINDS = (MAIL, FILE, INBOX)
    MAIL_KEYS = ("datum", "absender", "betreff", "anhang", "message_id", "mail_id")
    PATH_KEYS = ("pfad", "geaendert")
    # the provenance columns of a table row (document_origin; document_not_filed names the first 'origin_kind')
    COLUMNS = ("kind", "mail_date", "sender", "subject", "attachment", "message_key", "mail_id", "path",
               "modified_at")

    art: str
    datum: dt.date | None = None            # mail: day of the mail
    absender: str = ""
    betreff: str = ""
    anhang: str = ""                        # attachment name as in the mail
    message_id: str = ""                    # RFC Message-ID without <> (= mail index message_key)
    mail_id: int | None = None              # numeric id in the mail index, convenience only
    pfad: str = ""                          # datei: the path as given; eingang: the name in the drop zone
    geaendert: dt.datetime | None = None    # mtime, naive local time, microsecond = 0

    def __post_init__(self):
        if self.art not in self.KINDS:
            raise DocumentsError(f"Herkunft: art {self.art!r} unbekannt (erlaubt: {', '.join(self.KINDS)})")
        if self.art != self.MAIL and not self.pfad:
            raise DocumentsError(f"Herkunft {self.art}: pfad fehlt")

    # --- construction --------------------------------------------------------------------------------
    @classmethod
    def mail(cls, *, datum: dt.date | None, absender: str, betreff: str, anhang: str, message_id: str,
             mail_id: int | None = None) -> "Provenance":
        return cls(cls.MAIL, datum=datum, absender=absender or "", betreff=betreff or "", anhang=anhang or "",
                   message_id=message_id or "", mail_id=mail_id)

    @classmethod
    def file(cls, path: Path) -> "Provenance":
        """art datei: the path as given (absolute, not resolved - a mapped drive stays a drive), mtime"""
        path = Path(path)
        return cls(cls.FILE, pfad=str(path.absolute()), geaendert=cls._mtime(path))

    @classmethod
    def inbox(cls, path: Path) -> "Provenance":
        """art eingang: the file's name in the drop zone, mtime"""
        path = Path(path)
        return cls(cls.INBOX, pfad=path.name, geaendert=cls._mtime(path))

    @staticmethod
    def _mtime(path: Path) -> dt.datetime:
        try:
            seconds = path.stat().st_mtime
        except OSError as e:
            raise DocumentsError(f"{path}: Änderungszeit nicht lesbar ({e.strerror or e})") from None
        return dt.datetime.fromtimestamp(seconds).replace(microsecond=0)

    # --- comparison and output -----------------------------------------------------------------------
    def same_place(self, other: "Provenance") -> bool:
        """mail: same (message_id, anhang) - without a message_id on either side: same (mail_id,
        anhang, datum); datei: same path (os.path.normcase); eingang: same (pfad, geaendert)"""
        if self.art != other.art:
            return False
        if self.art == self.MAIL:
            if self.message_id and other.message_id:
                return (self.message_id, self.anhang) == (other.message_id, other.anhang)
            return (self.mail_id, self.anhang, self.datum) == (other.mail_id, other.anhang, other.datum)
        if self.art == self.FILE:
            return os.path.normcase(self.pfad) == os.path.normcase(other.pfad)
        return (self.pfad, self.geaendert) == (other.pfad, other.geaendert)

    def keys(self) -> tuple[str, ...]:
        """the sidecar keys of this art, in canonical order"""
        return self.MAIL_KEYS if self.art == self.MAIL else self.PATH_KEYS

    def line(self) -> str:
        """one German line for 'dokumente zeige' (a mail without attachment name: the mail's text,
        'Mailtext' - a conversation of 'dokumente mailtexte')"""
        changed = f" (geändert {self.geaendert:%d.%m.%Y %H:%M})" if self.geaendert else ""
        if self.art == self.FILE:
            return f"Datei {self.pfad}{changed}"
        if self.art == self.INBOX:
            return f"Eingang {self.pfad}{changed}"
        parts = ["Mail" if self.anhang else "Mailtext"]
        if self.datum:
            parts.append(f"vom {self.datum:%d.%m.%Y}")
        if self.absender:
            parts.append(f"von {self.absender}")
        text = " ".join(parts)
        if self.betreff:
            text += f" „{self.betreff}“"
        if self.anhang:
            text += f", Anhang {self.anhang}"
        return text

    # --- table columns (document_origin, document_not_filed: the one mapping) -----------------------
    def columns(self) -> tuple:
        """the values for COLUMNS, in that order (dates ISO, missing ones None)"""
        iso = lambda v: v.isoformat() if v is not None else None
        return (self.art, iso(self.datum), self.absender, self.betreff, self.anhang, self.message_id,
                self.mail_id, self.pfad, iso(self.geaendert))

    @classmethod
    def of_columns(cls, row, kind_column: str = "kind") -> "Provenance":
        """from a row holding COLUMNS (kind_column: the name of the column holding the art)"""
        return cls(row[kind_column], datum=dt.date.fromisoformat(row["mail_date"]) if row["mail_date"] else None,
                   absender=row["sender"], betreff=row["subject"], anhang=row["attachment"],
                   message_id=row["message_key"], mail_id=row["mail_id"], pfad=row["path"],
                   geaendert=dt.datetime.fromisoformat(row["modified_at"]) if row["modified_at"] else None)

    def to_dict(self) -> dict:
        """art and the keys of this art (dates ISO, missing values None)"""
        result = {"art": self.art}
        for key in self.keys():
            value = getattr(self, key)
            result[key] = value.isoformat() if isinstance(value, (dt.date, dt.datetime)) else value
        return result
