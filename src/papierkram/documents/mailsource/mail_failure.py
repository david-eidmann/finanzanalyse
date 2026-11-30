"""A mail whose attachments could not be staged (MailError - e.g. the mbox was compacted since the
last 'papierkram mail index' -, or an extract that does not match its JSON). The run goes on without it."""
from __future__ import annotations

from dataclasses import dataclass

from ...mail.search_hit import SearchHit


@dataclass(frozen=True)
class MailFailure:
    REINDEX_HINT = "'papierkram mail index' ausführen und erneut starten"

    mail_id: int
    date: str
    sender: str
    subject: str
    reason: str

    @classmethod
    def of(cls, hit: SearchHit, reason: str) -> "MailFailure":
        return cls(hit.id, (hit.date or "")[:10], hit.from_addr or hit.from_name or "", hit.subject or "", reason)

    def line(self) -> str:
        hint = "" if "papierkram mail index" in self.reason else f" - {self.REINDEX_HINT}"
        day = f" vom {self.date}" if self.date else ""
        return f"Mail {self.mail_id}{day} ({self.sender}, „{self.subject}“): {self.reason}{hint}"

    def to_dict(self) -> dict:
        return {"mail_id": self.mail_id, "datum": self.date or None, "absender": self.sender,
                "betreff": self.subject, "grund": self.reason}
