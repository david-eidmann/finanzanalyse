"""One conversation = one document of 'dokumente mailtexte': its mails in date order (at least one
seed), the subject without prefixes and the counterpart (base domain of the other side, or the whole
address at a private mailbox domain)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .conversation_member import ConversationMember


@dataclass(frozen=True)
class Conversation:
    members: tuple[ConversationMember, ...]
    subject: str
    counterpart: str

    @property
    def key(self) -> tuple[str, str]:
        return (self.subject.casefold(), self.counterpart)

    @property
    def first_date(self) -> datetime | None:
        dates = [m.when for m in self.members if m.when is not None]
        return min(dates) if dates else None

    @property
    def last_date(self) -> datetime | None:
        dates = [m.when for m in self.members if m.when is not None]
        return max(dates) if dates else None

    @property
    def message_keys(self) -> tuple[str, ...]:
        return tuple(m.entry.message_key for m in self.members)

    @property
    def mail_ids(self) -> tuple[int, ...]:
        return tuple(m.entry.id for m in self.members)

    @property
    def seeds(self) -> tuple[ConversationMember, ...]:
        return tuple(m for m in self.members if m.seed)

    @property
    def rules(self) -> tuple[str, ...]:
        """the rules that took its seeds, each once, in date order"""
        return tuple(dict.fromkeys(m.rule for m in self.members if m.seed and m.rule))

    @property
    def companions(self) -> tuple[ConversationMember, ...]:
        return tuple(m for m in self.members if not m.seed)

    @property
    def parties(self) -> tuple[str, ...]:
        """the senders in date order, each once (name, else address)"""
        names = (m.entry.from_name.strip() or m.entry.from_addr.strip() for m in self.members)
        return tuple(dict.fromkeys(n for n in names if n))

    @property
    def accounts(self) -> tuple[str, ...]:
        """the mail accounts of the live copies, sorted"""
        return tuple(sorted({account for m in self.members for account, _ in m.entry.places}))
