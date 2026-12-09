"""One draft lying in a drafts folder longer than [mail] old_draft_days, as the index knows it: head only (date,
recipients, subject), never the text. nr is the drafts book's number when the program saved it, else None
(a draft Gunnar wrote himself)."""
from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class OldDraft:
    date: str                  # local ISO time from the Date header
    account: str
    folder: str
    to: tuple[str, ...]
    subject: str
    message_key: str
    nr: int | None = None

    def with_nr(self, nr: int | None) -> "OldDraft":
        return replace(self, nr=nr)

    def to_dict(self) -> dict:
        return {"datum": self.date, "konto": self.account, "ordner": self.folder, "an": list(self.to),
                "betreff": self.subject, "nr": self.nr}
