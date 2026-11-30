"""One mail of a conversation: the catalog entry, whether it was selected itself (seed) or joined as a
companion, and whether Gunnar wrote it (own)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from ...mail.mail_catalog_entry import MailCatalogEntry


@dataclass(frozen=True)
class ConversationMember:
    entry: MailCatalogEntry
    seed: bool
    own: bool

    @property
    def when(self) -> datetime | None:
        """the mail's date (local time), None when the index has none readable"""
        try:
            return datetime.fromisoformat((self.entry.date or "")[:19])
        except ValueError:
            return None

    @property
    def sort_key(self) -> tuple[str, int]:
        return (self.entry.date or "", self.entry.id)
