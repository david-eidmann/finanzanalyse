"""One draft in the book: what was saved, where, and what the last check found. JSON keys are German like the
other books of the program; the texts themselves lie next to the book (DraftPaths), never in the entry."""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from .draft_status import DraftStatus


@dataclass(frozen=True)
class DraftEntry:
    nr: int
    created: str                     # local ISO time the save started
    account: str                     # account directory, e.g. 'imap.web.de'
    sender: str
    to: tuple[str, ...]
    subject: str
    attachments: tuple[tuple[str, str], ...]   # (file name, sha256)
    input_sha256: str                # normalised text handed to Thunderbird
    text_sha256: str                 # normalised text of the draft as saved (what 'stand' compares)
    mail_id: int                     # id in the mail index at save time
    message_key: str                 # Message-ID of the saved draft
    drafts_folder: str
    sent_folder: str
    copies: int = 1                  # live copies in the drafts folder right after saving
    status: DraftStatus | None = field(default=None)

    def with_status(self, status: DraftStatus) -> "DraftEntry":
        return replace(self, status=status)

    def to_dict(self) -> dict:
        return {"nr": self.nr, "zeit": self.created, "konto": self.account, "absender": self.sender,
                "an": list(self.to), "betreff": self.subject,
                "anhaenge": [{"name": n, "sha256": h} for n, h in self.attachments],
                "eingabe_sha256": self.input_sha256, "text_sha256": self.text_sha256, "mail_id": self.mail_id,
                "message_id": self.message_key, "entwurfsordner": self.drafts_folder,
                "gesendet_ordner": self.sent_folder, "kopien": self.copies,
                "stand": self.status.to_dict() if self.status else None}

    @classmethod
    def from_dict(cls, data: dict) -> "DraftEntry":
        return cls(nr=int(data["nr"]), created=data["zeit"], account=data["konto"], sender=data["absender"],
                   to=tuple(data["an"]), subject=data["betreff"],
                   attachments=tuple((a["name"], a["sha256"]) for a in data["anhaenge"]),
                   input_sha256=data["eingabe_sha256"], text_sha256=data["text_sha256"],
                   mail_id=int(data["mail_id"]), message_key=data["message_id"],
                   drafts_folder=data["entwurfsordner"], sent_folder=data["gesendet_ordner"],
                   copies=int(data.get("kopien", 1)),
                   status=DraftStatus.from_dict(data["stand"]) if data.get("stand") else None)
