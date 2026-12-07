"""One run of 'dokumente mails': select the mails (MailSelection, through the mail module's public
classes), stage their wanted attachments mail by mail (MailAttachmentStager) into the run's own
staging folder, then hand all of them to the one intake pipeline (Intake.run): hash duplicates,
text-identical versions, the bank statement guard, budget, parallel calls, provenance and the report
apply unchanged. The staging folder is the run's own and gone afterwards in every case
(MailStaging); a real run holds the run lock (ArchiveRunLock) from before staging to the end -
taken before anything is collected for the list 'nicht aufgenommen', so a busy lock loses nothing.
One mail that cannot be staged is that mail's entries (MailAttachmentStager), the run goes on; a
staging stopped as a whole (Ctrl+C, an error outside one mail) still writes what it collected - the
left-out attachments, the staged ones as 'nicht_versucht' - through the intake's NotFiledRun, as
Intake.run would at its end, then the error goes on.

No mail index yet: the mail module's own error, before anything is created. The mail index is only
read (MailSearch, MessageReader); nothing here writes it."""
from __future__ import annotations

import contextlib
import logging
from typing import Callable

from ...mail.mail_context import MailContext
from ...mail.mail_extractor import MailExtractor
from ...mail.mail_search import MailSearch
from ...mail.message_reader import MessageReader
from ...mail.repository import MailRepository
from ..intake.archive_run_lock import ArchiveRunLock
from ..intake.intake import Intake
from ..intake.intake_report import IntakeReport
from ..intake.intake_source import IntakeSource
from ..intake.not_filed_run import NotFiledRun
from ..intake.source_collector import SourceCollector
from .address_exclusion import AddressExclusion
from .attachment_filter import AttachmentFilter
from .folder_exclusion import FolderExclusion
from .mail_attachment_stager import MailAttachmentStager
from .mail_run_report import MailRunReport
from .mail_selection import MailSelection
from .mail_staging import MailStaging
from .sender_exclusion import SenderExclusion

log = logging.getLogger("papierkram.documents.mailsource")


class MailArchiveRun:
    PROGRESS_EVERY = 100           # one progress line per this many mails

    def __init__(self, ctx, selection: MailSelection, attachment_filter: AttachmentFilter,
                 excluded_senders: tuple[str, ...], collector: SourceCollector, intake: Intake,
                 progress: Callable[[str], None] | None = None):
        self.ctx = ctx
        self.selection = selection
        self.filter = attachment_filter
        self.exclusion = SenderExclusion([*excluded_senders, *intake.rules.excluded_senders])
        self.addresses = AddressExclusion(intake.rules.excluded_addresses)
        self.folders = FolderExclusion(intake.rules.excluded_mail_folders)
        self.collector = collector
        self.intake = intake
        self.progress = progress

    def run(self) -> tuple[MailRunReport, IntakeReport]:
        with contextlib.ExitStack() as stack:
            index = stack.enter_context(MailContext(self.ctx).open_index())
            search = MailSearch(index)
            hits = self.selection.hits(search, self.filter)
            report = MailRunReport(self.selection.describe(), mails_found=len(hits))
            if not self.intake.dry_run:      # the run lock before staging; Intake.run takes it again
                stack.enter_context(ArchiveRunLock(self.ctx.data_dir))
            staging = stack.enter_context(MailStaging(self.ctx.data_dir))
            repo = MailRepository(index)
            stager = MailAttachmentStager(MailExtractor(search, MessageReader(index)), staging, self.filter,
                                          self.exclusion, self.collector, report, self.addresses,
                                          repo.addresses_by_key(h.message_id for h in hits),
                                          self.intake.excluded_sources(), self.folders,
                                          repo.places_by_key(h.message_id for h in hits))
            if hits:
                self._say(f"Gunnar, ich lese die Anhänge aus {len(hits)} Mail(s) nach {staging.path} "
                          "(beim ersten Lauf über alle Finanzmails dauert das einige Minuten) ...")
            sources: list[IntakeSource] = []
            try:
                for number, hit in enumerate(hits, 1):
                    sources += stager.stage(hit)
                    if number % self.PROGRESS_EVERY == 0 or number == len(hits):
                        self._say(f"  [{number}/{len(hits)}] Mails gelesen, {len(sources)} Anhänge ausgewählt")
            except BaseException:       # Ctrl+C or an error outside one mail: Intake.run is never reached
                NotFiledRun(self.intake, self.collector.not_filed).record(sources, [], real_run=not self.intake.dry_run)
                raise
            if sources:
                self._say(f"Prüfe {len(sources)} Anhänge (Prüfsumme, Seiten, Textebene, Archiv, Kontoauszug) ...")
            intake_report = self.intake.run(sources, self.collector.notes, report.boilerplate,
                                            self.collector.not_filed, boilerplate_names=self.filter.boilerplate)
        log.info("dokumente mails: %d mails found, %d read, %d attachments, %d mail failures",
                 report.mails_found, report.mails_read, report.attachments, len(report.failures))
        return report, intake_report

    def _say(self, text: str) -> None:
        if self.progress is not None:
            self.progress(text)
