"""Holding conversations back, failing closed: a hit on ANY mail of a conversation (seed or companion)
holds the WHOLE conversation back - replies quote and discuss the excluded mail.

Handles (rules file [zurueckhalten] = origin 'regeln', command line = 'aufruf'):
- id: rules file Message-IDs (they survive an index rebuild), command line index ids;
- betreff: fnmatch on the casefolded subject without prefixes;
- absender: part of ANY address of the mail (sender or a recipient), casefold - plus extra_senders,
  the [mail] ohne_absender of archivquellen.toml (origin 'regeln');
- konto: part of the account of a live copy, casefold."""
from __future__ import annotations

import fnmatch
from typing import Iterable

from ...mail.mail_catalog_entry import MailCatalogEntry
from .conversation import Conversation
from .held_back import HeldBack
from .mail_text_rules import MailTextRules
from .subject_line import SubjectLine

RULES, CALL = "regeln", "aufruf"


class HoldBack:
    def __init__(self, rules: MailTextRules, ids: Iterable[int] = (), subjects: Iterable[str] = (),
                 senders: Iterable[str] = (), accounts: Iterable[str] = (), extra_senders: Iterable[str] = ()):
        self._fold = MailTextRules.fold
        self.message_ids = tuple((m, RULES) for m in rules.hold_message_ids)
        self.ids = tuple((int(i), CALL) for i in ids)
        self.subjects = self._patterns(((p, RULES) for p in rules.hold_subjects), ((p, CALL) for p in subjects))
        self.senders = self._patterns(((p, RULES) for p in (*rules.hold_senders, *extra_senders)),
                                      ((p, CALL) for p in senders))
        self.accounts = self._patterns(((p, RULES) for p in rules.hold_accounts), ((p, CALL) for p in accounts))

    @staticmethod
    def _patterns(*sources) -> tuple[tuple[str, str, str], ...]:
        """(pattern as written, folded, origin) without empty ones"""
        return tuple((p.strip(), MailTextRules.fold(p), origin) for source in sources for p, origin in source
                     if p and p.strip())

    def hit(self, conversation: Conversation) -> HeldBack | None:
        for member in conversation.members:
            found = self._hit(member.entry)
            if found is not None:
                handle, pattern, origin = found
                return HeldBack(conversation=conversation, handle=handle, pattern=pattern, origin=origin)
        return None

    def unmatched_ids(self, conversations: Iterable[Conversation]) -> tuple[tuple[str, str], ...]:
        """(id or Message-ID, origin) of the id holds that are no member of any conversation - they hold
        nothing back, the preview must say so"""
        keys = {m.entry.message_key for c in conversations for m in c.members}
        ids = {m.entry.id for c in conversations for m in c.members}
        return (tuple((k, o) for k, o in self.message_ids if k not in keys)
                + tuple((str(i), o) for i, o in self.ids if i not in ids))

    def _hit(self, entry: MailCatalogEntry) -> tuple[str, str, str] | None:
        for message_id, origin in self.message_ids:
            if entry.message_key == message_id:
                return "id", message_id, origin
        for mail_id, origin in self.ids:
            if entry.id == mail_id:
                return "id", str(mail_id), origin
        if self.subjects:
            subject = self._fold(SubjectLine(entry.subject).bare)
            for pattern, folded, origin in self.subjects:
                if fnmatch.fnmatchcase(subject, folded):
                    return "betreff", pattern, origin
        if self.senders:
            fields = [self._fold(f) for f in (entry.from_addr, entry.to_addrs) if f]   # whole field: fail closed
            for pattern, folded, origin in self.senders:
                if any(folded in f for f in fields):
                    return "absender", pattern, origin
        for pattern, folded, origin in self.accounts:
            if any(folded in self._fold(account) for account, _ in entry.places):
                return "konto", pattern, origin
        return None
