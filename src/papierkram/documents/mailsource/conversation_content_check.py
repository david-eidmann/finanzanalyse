"""The content check of one 'dokumente mailtexte' run (MailTextPlanner's ContentCheck): reads the mails of
the conversations the planner names (ConversationReader - the stager later gets them from memory) and
decides them on Gunnar's private name list (NameClassification: certain, classified or free), before
anything is staged.

Read are only conversations whose content can matter:
- new or grown ones (they would be staged);
- known ones (all mails archived) of the same subject as a new or grown one - a hit there spreads to
  the forward or reply (ConversationHoldSpread), which then goes the local path too;
- never a removed one ('dokumente entfernen': never read again).
A conversation whose mails cannot be read is not checked - fail closed: it is treated as a hit (handle
'name', verdict 'nicht_lesbar', spread like any hit) and goes the local path. If the stager can read it
later, it is archived locally without being sent; if not, it is listed 'nicht_lesbar'. Never the API
unchecked."""
from __future__ import annotations

import logging
from typing import Callable

from ..mailtext.conversation import Conversation
from ..mailtext.conversation_names import ConversationNames
from ..mailtext.held_back import HeldBack
from .conversation_archive import ConversationArchive
from .conversation_reader import ConversationReader
from .conversation_standing import ConversationStanding
from .name_classification import NameClassification

log = logging.getLogger("papierkram.documents.mailsource")


class ConversationContentCheck:
    PROGRESS_EVERY = 100
    UNREADABLE = "nicht_lesbar"         # verdict of a conversation that could not be read for the check
    UNCHECKED, ORIGIN = "(nicht geprüft)", "pruefung"

    def __init__(self, decision: NameClassification, archive: ConversationArchive, reader: ConversationReader,
                 progress: Callable[[str], None] | None = None):
        self.decision = decision
        self.archive = archive
        self.reader = reader
        self.progress = progress
        self.read = 0                   # conversations read for the check (the report counts them)

    def __call__(self, conversations: list[Conversation]) -> list[HeldBack | None]:
        standings = self.archive.classify(conversations)
        subjects = {s.conversation.subject.casefold() for s in standings if s.taken}
        chosen = [s.taken or (s.state == ConversationStanding.KNOWN and s.conversation.subject.casefold() in subjects)
                  for s in standings]
        total = sum(chosen)
        if total:
            self._say(f"Gunnar, ich lese die Mails von {total} Gespräch(en) und suche die Namen aus "
                      "[privat] nur_lokal ...")
        hits: list[HeldBack | None] = []
        for conversation, take in zip(conversations, chosen):
            hits.append(self._judge(conversation) if take else None)
            if take:
                self.read += 1
                if self.read % self.PROGRESS_EVERY == 0 or self.read == total:
                    self._say(f"  [{self.read}/{total}] Gespräche auf Namen geprüft")
        return hits

    def _judge(self, conversation: Conversation) -> HeldBack | None:
        try:
            mails = self.reader.mails(conversation)
        except self.reader.errors() as e:
            log.warning("conversation %r not checked for private names (goes the local path): %s",
                        conversation.subject, e)
            return HeldBack(conversation=conversation, handle=ConversationNames.HANDLE, pattern=self.UNCHECKED,
                            origin=self.ORIGIN, verdict=self.UNREADABLE)
        return self.decision.decide(conversation, mails)

    def _say(self, text: str) -> None:
        if self.progress is not None:
            self.progress(text)
