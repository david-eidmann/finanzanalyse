"""Where a mail conversation of 'dokumente mailtexte' comes from, from the mail index alone (catalog
entries - nothing read): one Provenance.mail per mail WITHOUT attachment name (= the mail's text; date,
'Name <adresse>', subject, Message-ID, index id), the name its staged file gets and its entry on the list
'nicht aufgenommen'. The entry uses the first mail's provenance and the file name, exactly as the staged
source does (IntakeSource.not_filed), so a held-back, unreadable or failed conversation keeps ONE key
from run to run and loses it once it is archived."""
from __future__ import annotations

import datetime as dt

from ...mail.mail_catalog_entry import MailCatalogEntry
from ...mail.mail_extractor import MailExtractor
from ..archive.provenance import Provenance
from ..mailtext.conversation import Conversation
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_reason import NotFiledReason


class ConversationPlace:
    PREFIX = "Schriftwechsel"
    SUFFIX = ".mailtext"
    NO_SUBJECT = "ohne Betreff"

    def __init__(self, conversation: Conversation):
        self.conversation = conversation

    def file_name(self) -> str:
        """'Schriftwechsel <subject>.mailtext', Windows-safe (MailExtractor.safe_name)"""
        subject = " ".join(self.conversation.subject.split()) or self.NO_SUBJECT
        return MailExtractor.safe_name(f"{self.PREFIX} {subject}{self.SUFFIX}", "", 0)

    def provenances(self) -> tuple[Provenance, ...]:
        """one per mail, in the conversation's (date) order"""
        return tuple(self.provenance(m.entry) for m in self.conversation.members)

    @staticmethod
    def provenance(entry: MailCatalogEntry) -> Provenance:
        try:
            day = dt.date.fromisoformat(entry.date[:10]) if entry.date else None
        except ValueError:
            day = None
        sender = f"{entry.from_name} <{entry.from_addr}>".strip() if entry.from_name else entry.from_addr
        return Provenance.mail(datum=day, absender=sender, betreff=entry.subject or "", anhang="",
                               message_id=entry.message_key, mail_id=entry.id)

    def entry(self, reason: NotFiledReason, text: str) -> NotFiledEntry:
        """the conversation on the list 'nicht aufgenommen' (nothing read: no size, no sha256)"""
        return NotFiledEntry.of(self.provenances()[0], reason, text, name=self.file_name())
