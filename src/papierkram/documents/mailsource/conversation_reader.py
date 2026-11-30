"""Reads the mails of a conversation as ConversationMail, each mail once per run: the hold-back by content
(ConversationContentCheck) reads before anything is staged, the stager (ConversationStager) then gets
the same mails from memory - a preview reads every mail once.

Every mail is read through the mail module (MessageReader.read - it checks the Message-ID at the offset -
and MessageParser.parse uncapped). A mail that cannot be read raises MailError, or MailSourceError when
the email package cannot parse it or it is not the indexed mail (see errors())."""
from __future__ import annotations

import datetime as dt

from ...mail.mail_error import MailError
from ...mail.message_parser import MessageParser
from ...mail.message_reader import MessageReader
from ..mailtext.conversation import Conversation
from ..mailtext.conversation_attachment import ConversationAttachment
from ..mailtext.conversation_mail import ConversationMail
from ..mailtext.conversation_member import ConversationMember
from .mail_source_error import MailSourceError


class ConversationReader:
    BROKEN = "broken:"          # an index key the mail module gave a mail it could not identify

    def __init__(self, reader: MessageReader):
        self.reader = reader
        self.parser = MessageParser()
        self._read: dict[int, ConversationMail] = {}

    def mails(self, conversation: Conversation) -> tuple[ConversationMail, ...]:
        """every mail of the conversation in its date order"""
        return tuple(self.mail(member) for member in conversation.members)

    def mail(self, member: ConversationMember) -> ConversationMail:
        entry = member.entry
        if entry.id not in self._read:
            self._read[entry.id] = self._parse(member)
        return self._read[entry.id]

    def _parse(self, member: ConversationMember) -> ConversationMail:
        entry = member.entry
        raw = self.reader.read(entry.id)
        try:
            parsed = self.parser.parse(raw, body_max_chars=None)
        except Exception as e:      # noqa: BLE001 - the email package raises anything on a broken mail
            raise MailSourceError(f"Mail {entry.id}: nicht zerlegbar ({type(e).__name__}: {e})") from None
        if parsed.message_key != entry.message_key and not entry.message_key.startswith(self.BROKEN):
            raise MailSourceError(f"Mail {entry.id}: liest sich als {parsed.message_key!r}, im Index steht "
                                  f"{entry.message_key!r} - 'papierkram mail index' ausführen")
        sender = f"{parsed.from_name} <{parsed.from_addr}>" if parsed.from_name else parsed.from_addr
        attachments = tuple(ConversationAttachment(a.filename, a.content_type, a.size) for a in parsed.attachments)
        return ConversationMail(message_id=entry.message_key, date=self._date(parsed.date), sender=sender,
                                recipients=tuple(r.strip() for r in parsed.to.split(",")), subject=parsed.subject,
                                own=member.own, attachments=attachments, body=parsed.body_text)

    @staticmethod
    def _date(value: str | None) -> dt.datetime | None:
        try:
            return dt.datetime.fromisoformat(value) if value else None
        except ValueError:
            return None

    @staticmethod
    def errors() -> tuple[type[Exception], ...]:
        """what mails() raises for a conversation that cannot be read"""
        return (MailError, MailSourceError, UnicodeError)     # UnicodeError: a body that cannot be written as UTF-8
