"""Writes one conversation into the run's staging folder and builds its intake source (design 6 step 3):

- every mail read through the mail module (MessageReader.read - it checks the Message-ID at the offset -
  and MessageParser.parse uncapped), in the conversation's date order, as ConversationMail;
- rendered by ConversationFile (every mail complete; the same mails render the same bytes) to
  <staging>/texte/<n>/Schriftwechsel <subject>.mailtext (AtomicWriter, a Windows-safe name);
- IntakeSource: origin MAIL, removed after storing, hints date = last mail, title = subject, sender =
  the counterpart; presets = the run's plus the predecessors' Akten; provenance = the first mail,
  more_provenance = the others (one Provenance.mail without attachment name per mail).

A mail that cannot be read raises MailError (or MailSourceError: the email package cannot parse it, or
it is not the indexed mail); every mail is read before anything is written, so nothing of such a
conversation is staged."""
from __future__ import annotations

import datetime as dt
import logging

from ...core.atomic_writer import AtomicWriter
from ...mail.mail_error import MailError
from ...mail.message_parser import MessageParser
from ...mail.message_reader import MessageReader
from ..intake.intake_presets import IntakePresets
from ..intake.intake_source import IntakeSource
from ..mailtext.conversation_attachment import ConversationAttachment
from ..mailtext.conversation_file import ConversationFile
from ..mailtext.conversation_mail import ConversationMail
from ..mailtext.conversation_member import ConversationMember
from ..mailtext.conversation_text import ConversationText
from ..transcription.transcription_hints import TranscriptionHints
from .conversation_place import ConversationPlace
from .conversation_standing import ConversationStanding
from .mail_source_error import MailSourceError
from .mail_staging import MailStaging
from .staged_conversation import StagedConversation

log = logging.getLogger("finanzanalyse.documents.mailsource")


class ConversationStager:
    FOLDER = "texte"
    BROKEN = "broken:"          # an index key the mail module gave a mail it could not identify

    def __init__(self, reader: MessageReader, staging: MailStaging, presets: IntakePresets, local: bool):
        self.reader = reader
        self.parser = MessageParser()
        self.staging = staging
        self.presets = presets
        self.local = local

    def stage(self, standing: ConversationStanding, number: int) -> StagedConversation:
        conversation = standing.conversation
        place = ConversationPlace(conversation)
        mails = tuple(self._mail(member) for member in conversation.members)
        folder = self.staging.path / self.FOLDER / str(number)
        folder.mkdir(parents=True)
        path = AtomicWriter(folder / place.file_name()).write_bytes(ConversationFile.render(mails))
        chars = len(ConversationText(mails).extracted().text)
        first, *more = place.provenances()
        last = conversation.last_date
        presets = IntakePresets(akten=tuple(dict.fromkeys((*self.presets.akten, *standing.akten))),
                                tags=self.presets.tags)
        source = IntakeSource(path, IntakeSource.MAIL, local=self.local, remove_after=True,
                              original_name=path.name,
                              hints=TranscriptionHints(date=last.date() if last else None,
                                                       title=conversation.subject or None,
                                                       sender=conversation.counterpart or None),
                              presets=presets, provenance=first, more_provenance=tuple(more))
        log.info("staged conversation %s (%d mails, %d characters)", path.name, len(mails), chars)
        return StagedConversation(standing, source, chars)

    def _mail(self, member: ConversationMember) -> ConversationMail:
        entry = member.entry
        raw = self.reader.read(entry.id)
        try:
            parsed = self.parser.parse(raw, body_max_chars=None)
        except Exception as e:      # noqa: BLE001 - the email package raises anything on a broken mail
            raise MailSourceError(f"Mail {entry.id}: nicht zerlegbar ({type(e).__name__}: {e})") from None
        if parsed.message_key != entry.message_key and not entry.message_key.startswith(self.BROKEN):
            raise MailSourceError(f"Mail {entry.id}: liest sich als {parsed.message_key!r}, im Index steht "
                                  f"{entry.message_key!r} - 'finanz mail index' ausführen")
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
        """what stage() raises for a conversation that cannot be staged (the run goes on)"""
        return (MailError, MailSourceError, UnicodeError)     # UnicodeError: a body that cannot be written as UTF-8
