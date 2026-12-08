"""The state of one draft as the last 'mail entwurf stand' found it (kept in the book, shown by 'liste'):
exactly one of unveraendert, bearbeitet, gesendet, nicht_gefunden."""
from __future__ import annotations

from dataclasses import dataclass

from .draft_error import DraftError


@dataclass(frozen=True)
class DraftStatus:
    UNCHANGED, EDITED, SENT, MISSING = "unveraendert", "bearbeitet", "gesendet", "nicht_gefunden"
    LABELS = {UNCHANGED: "unverändert", EDITED: "von Gunnar bearbeitet", SENT: "gesendet",
              MISSING: "nicht gefunden"}

    state: str
    checked_at: str                  # local ISO time of the check
    mail_id: int | None = None       # the mail that counts (newest copy), None when nothing was found
    message_key: str | None = None
    folder: str | None = None
    copies: int = 0                  # live copies of the draft in the drafts folder (or of the sent mail)
    text_sha256: str | None = None   # normalised text of that mail
    text_differs: bool | None = None  # against the saved draft text (None: nothing found)

    def __post_init__(self):
        if self.state not in self.LABELS:
            raise DraftError(f"Zustand {self.state!r} gibt es nicht ({', '.join(self.LABELS)})")

    @property
    def label(self) -> str:
        return self.LABELS[self.state]

    def to_dict(self) -> dict:
        return {"zustand": self.state, "zeit": self.checked_at, "mail_id": self.mail_id,
                "message_id": self.message_key, "ordner": self.folder, "kopien": self.copies,
                "text_sha256": self.text_sha256, "text_abweichend": self.text_differs}

    @classmethod
    def from_dict(cls, data: dict) -> "DraftStatus":
        return cls(state=data["zustand"], checked_at=data["zeit"], mail_id=data.get("mail_id"),
                   message_key=data.get("message_id"), folder=data.get("ordner"), copies=data.get("kopien", 0),
                   text_sha256=data.get("text_sha256"), text_differs=data.get("text_abweichend"))
