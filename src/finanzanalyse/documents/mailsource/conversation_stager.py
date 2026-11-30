"""Writes one conversation into the run's staging folder and builds its intake source (design 6 step 3):

- every mail through ConversationReader (read once per run: the hold-back by content may have read it
  already), in the conversation's date order, as ConversationMail;
- rendered by ConversationFile (every mail complete; the same mails render the same bytes) to
  <staging>/texte/<n>/Schriftwechsel <subject>.mailtext (AtomicWriter, a Windows-safe name);
- IntakeSource: origin MAIL, removed after storing, hints date = last mail, title = subject, sender =
  the counterpart; presets = the run's plus the predecessors' Akten; provenance = the first mail,
  more_provenance = the others (one Provenance.mail without attachment name per mail).

A mail that cannot be read raises MailError (or MailSourceError: the email package cannot parse it, or
it is not the indexed mail); every mail is read before anything is written, so nothing of such a
conversation is staged."""
from __future__ import annotations

import logging

from ...core.atomic_writer import AtomicWriter
from ..intake.intake_presets import IntakePresets
from ..intake.intake_source import IntakeSource
from ..mailtext.conversation_file import ConversationFile
from ..mailtext.conversation_text import ConversationText
from ..transcription.transcription_hints import TranscriptionHints
from .conversation_place import ConversationPlace
from .conversation_reader import ConversationReader
from .conversation_standing import ConversationStanding
from .mail_staging import MailStaging
from .staged_conversation import StagedConversation

log = logging.getLogger("finanzanalyse.documents.mailsource")


class ConversationStager:
    FOLDER = "texte"

    def __init__(self, reader: ConversationReader, staging: MailStaging, presets: IntakePresets, local: bool):
        self.reader = reader
        self.staging = staging
        self.presets = presets
        self.local = local

    def stage(self, standing: ConversationStanding, number: int, local: bool = False) -> StagedConversation:
        """local: this conversation goes the local path also when the run does not (private name list)"""
        conversation = standing.conversation
        place = ConversationPlace(conversation)
        mails = self.reader.mails(conversation)
        folder = self.staging.path / self.FOLDER / str(number)
        folder.mkdir(parents=True)
        path = AtomicWriter(folder / place.file_name()).write_bytes(ConversationFile.render(mails))
        chars = len(ConversationText(mails).extracted().text)
        first, *more = place.provenances()
        last = conversation.last_date
        presets = IntakePresets(akten=tuple(dict.fromkeys((*self.presets.akten, *standing.akten))),
                                tags=self.presets.tags)
        source = IntakeSource(path, IntakeSource.MAIL, local=self.local or local, remove_after=True,
                              original_name=path.name,
                              hints=TranscriptionHints(date=last.date() if last else None,
                                                       title=conversation.subject or None,
                                                       sender=conversation.counterpart or None),
                              presets=presets, provenance=first, more_provenance=tuple(more))
        log.info("staged conversation %s (%d mails, %d characters)", path.name, len(mails), chars)
        return StagedConversation(standing, source, chars)

    @staticmethod
    def errors() -> tuple[type[Exception], ...]:
        """what stage() raises for a conversation that cannot be staged (the run goes on)"""
        return ConversationReader.errors()
