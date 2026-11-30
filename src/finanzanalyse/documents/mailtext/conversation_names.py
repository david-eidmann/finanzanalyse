"""Gunnar's private name list (PrivateNames) applied to a mail conversation (handle 'name'): which
conversations go the local path in the same run - full text, never sent to the API.

The text looked at is a superset of what the API would see: per mail (ConversationMail, read in full)
subject, sender, recipients, attachment names and the complete body (also the parts the reading text
leaves out as repeated), plus per member of the index sender name and address, recipients and subject,
and the conversation's subject and counterpart. find() gives the NameFinding (certain or ambiguous);
held() the HeldBack the planner spreads (pattern as written, origin einstellungen | aufruf, verdict)."""
from __future__ import annotations

from typing import Iterable

from ..name_finding import NameFinding
from ..private_names import PrivateNames
from .conversation import Conversation
from .conversation_mail import ConversationMail
from .held_back import HeldBack


class ConversationNames:
    HANDLE = "name"

    def __init__(self, names: PrivateNames | None = None):
        self.names = names or PrivateNames()

    def __bool__(self) -> bool:
        return bool(self.names)

    @property
    def patterns(self):
        return self.names.patterns

    def find(self, conversation: Conversation, mails: Iterable[ConversationMail]) -> NameFinding | None:
        return self.names.find(self._texts(conversation, mails))

    def held(self, conversation: Conversation, finding: NameFinding, verdict: str = "") -> HeldBack:
        return HeldBack(conversation=conversation, handle=self.HANDLE, pattern=finding.pattern.written,
                        origin=finding.pattern.origin, verdict=verdict)

    @staticmethod
    def _texts(conversation: Conversation, mails: Iterable[ConversationMail]) -> list[str]:
        texts = [conversation.subject, conversation.counterpart]
        for member in conversation.members:
            e = member.entry
            texts += [e.from_name, e.from_addr, e.to_addrs or "", e.subject]
        for mail in mails:
            texts += [mail.subject, mail.sender, *mail.recipients, *(a.name or "" for a in mail.attachments),
                      mail.body]
        return texts
