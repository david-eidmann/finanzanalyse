"""One mail 'dokumente mailtexte' does not select, as 'mailtexte --nicht-ausgewaehlt' lists it: index id,
date (local time ISO, as the index stores it), sender, subject, account and the selection's reason."""
from __future__ import annotations

from dataclasses import dataclass

from ...mail.mail_catalog_entry import MailCatalogEntry


@dataclass(frozen=True)
class UnselectedMail:
    id: int
    date: str | None
    sender: str
    subject: str
    account: str
    reason: str

    @classmethod
    def of(cls, entry: MailCatalogEntry, reason: str) -> "UnselectedMail":
        sender = f"{entry.from_name} <{entry.from_addr}>" if entry.from_name else entry.from_addr
        return cls(id=entry.id, date=entry.date, sender=sender, subject=entry.subject, account=entry.account,
                   reason=reason)

    @property
    def day(self) -> str:
        return (self.date or "")[:10]

    def line(self) -> str:
        return f"{self.day or '(ohne Datum)':<10}  #{self.id:<6} {self.sender} - „{self.subject or '(ohne Betreff)'}“"

    def to_dict(self) -> dict:
        return {"id": self.id, "datum": self.date, "absender": self.sender, "betreff": self.subject,
                "konto": self.account, "grund": self.reason}
