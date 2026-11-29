"""Turns one selected mail into intake sources, one mail at a time (only that mail's bytes are read;
its attachments go to disk, never all into memory):

1. sender excluded (SenderExclusion) -> nothing read; its wanted attachments (boilerplate included)
   count as skipped;
2. the index's attachment list judged by AttachmentFilter; the skipped ones are counted by reason,
   boilerplate (AttachmentFilter.BOILERPLATE) is listed by name in report.boilerplate instead;
   no wanted attachment -> the mail is not read at all;
3. MailExtractor writes the attachments (only PDFs when no images are wanted) with their JSON into
   staging/<ID>/; a mail that cannot be read (MailError) is a named failure, its folder is dropped,
   the run goes on;
4. each extracted file is judged once more from its JSON: unwanted -> deleted from staging at once;
   wanted without a document extension (content type pdf/jpeg/png) -> renamed with the extension;
5. SourceCollector.mail(item): an IntakeSource of origin MAIL, removed after storing, with the
   hints, presets and the provenance of its mail ([[herkunft]])."""
from __future__ import annotations

import logging
from pathlib import Path

from ...mail.mail_error import MailError
from ...mail.mail_extractor import MailExtractor
from ...mail.search_hit import SearchHit
from ..documents_error import DocumentsError
from ..intake.intake_source import IntakeSource
from ..intake.source_collector import SourceCollector
from ..mail_inbox_item import MailInboxItem
from .attachment_filter import AttachmentFilter
from .mail_failure import MailFailure
from .mail_run_report import MailRunReport
from .mail_staging import MailStaging
from .sender_exclusion import SenderExclusion

log = logging.getLogger("finanzanalyse.documents.mailsource")


class MailAttachmentStager:
    def __init__(self, extractor: MailExtractor, staging: MailStaging, attachment_filter: AttachmentFilter,
                 exclusion: SenderExclusion, collector: SourceCollector, report: MailRunReport):
        self.extractor = extractor
        self.staging = staging
        self.filter = attachment_filter
        self.exclusion = exclusion
        self.collector = collector
        self.report = report

    def stage(self, hit: SearchHit) -> list[IntakeSource]:
        report = self.report
        verdicts = [self.filter.reason(a["filename"], a["content_type"], a["size"]) for a in hit.attachments]
        wanted = verdicts.count(None)
        if self.exclusion.match(hit.from_addr):
            report.mails_excluded += 1
            report.skip(MailRunReport.EXCLUDED_SENDER, wanted + verdicts.count(AttachmentFilter.BOILERPLATE))
            return []
        for attachment, reason in zip(hit.attachments, verdicts):
            if reason == AttachmentFilter.BOILERPLATE:
                report.boilerplate.append(self._boilerplate_name(attachment["filename"], hit.id))
            elif reason is not None:
                report.skip(reason)
        if not wanted:
            report.mails_without += 1
            return []
        try:
            files = self.extractor.extract(hit.id, self.staging.path, eml=False, attachments=True,
                                           attachment_type=None if self.filter.images else "pdf")
            sources = [s for s in (self._source(f) for f in files) if s is not None]
        except (MailError, DocumentsError) as e:
            log.warning("mail %d not staged: %s", hit.id, e)
            self.staging.discard(hit.id)
            report.failures.append(MailFailure.of(hit, str(e)))
            return []
        report.mails_read += 1
        report.domains += [SenderExclusion.domain(hit.from_addr)] * len(sources)
        return sources

    def _source(self, file: Path) -> IntakeSource | None:
        item = MailInboxItem.load(file)
        name = item.original_name or file.name
        reason = self.filter.reason(name, item.content_type, file.stat().st_size)
        if reason is not None:
            entry = self._boilerplate_name(name, file.parent.name)
            if reason == AttachmentFilter.BOILERPLATE and entry not in self.report.boilerplate:
                self.report.boilerplate.append(entry)     # the index named it otherwise
            log.info("%s: not wanted after extraction (%s) - removed from staging", file.name, item.content_type)
            file.unlink()
            item.sidecar.unlink(missing_ok=True)
            return None
        staged = self.filter.staged_name(file.name, item.content_type)
        if staged != file.name:
            item = MailInboxItem.load(self._rename(file, item.sidecar, staged))
        return self.collector.mail(item)

    @staticmethod
    def _boilerplate_name(name: str, mail_id) -> str:
        """how a left-out attachment is named in the report"""
        return f"{name} (Mail {mail_id})"

    @staticmethod
    def _rename(file: Path, sidecar: Path, name: str) -> Path:
        """file and its JSON to a free name with the document extension"""
        stem, suffix = Path(name).stem, Path(name).suffix
        target, n = file.with_name(name), 2
        while target.exists() or MailInboxItem.sidecar_of(target).exists():
            target, n = file.with_name(f"{stem}_{n}{suffix}"), n + 1
        file.rename(target)
        sidecar.rename(MailInboxItem.sidecar_of(target))
        return target
