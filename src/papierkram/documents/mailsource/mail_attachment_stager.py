"""Turns one selected mail into intake sources, one mail at a time (only that mail's bytes are read;
its attachments go to disk, never all into memory):

first, an attachment Gunnar excluded ('dokumente ausschliessen', by its place: ExcludedSources.by_key of
   the key MailAttachmentPlace builds) -> listed as 'ausgeschlossen' first, counted as skipped, never
   wanted: a mail with nothing else wanted is not read at all; when the mail is read for another
   attachment, the extractor writes it to staging with the rest and it is deleted unread (as every
   attachment the index judged unwanted);
0. a mail from or to a shared mailbox ([mail] ohne_adresse, AddressExclusion on the mail's addresses
   from the index - sender, To, Cc: MailRepository.addresses_by_key, one query per run) -> nothing read, own counter; its wanted attachments (boilerplate included) are listed
   as 'absender' naming the address - also with --lokal and --ids;
0b. a mail whose every live copy lies in a folder without post ([mail] ohne_ordner: drafts, templates,
   outbox - FolderExclusion on the places from the index, MailRepository.places_by_key, one query per run)
   -> nothing read, own counter, nothing on the list 'nicht aufgenommen' (it is no post) - also with --ids;
1. sender excluded (SenderExclusion) -> nothing read; its wanted attachments (boilerplate included)
   count as skipped;
2. the index's attachment list judged by AttachmentFilter; the skipped ones are counted by reason,
   boilerplate (AttachmentFilter.BOILERPLATE) is listed by name in report.boilerplate instead;
   no wanted attachment -> the mail is not read at all;
3. MailExtractor writes all attachments of the mail with their JSON into staging/<ID>/; a mail that
   cannot be read (MailError) is a named failure, its folder is dropped, the run goes on - so is a
   file error or any other exception while staging that one mail (listed as 'fehler' with its text);
   a wanted attachment of the index's list the extraction did not deliver (the mailbox changed since
   the index) is listed as 'nicht_lesbar';
4. each extracted file the index already judged unwanted is deleted from staging at once (its count
   and list entry come from step 2); every other one is judged once more from its JSON: unwanted ->
   deleted with a list entry; wanted without the extension of its type (by content type) -> renamed
   with that extension (a zip stays a zip: the intake unpacks it);
5. SourceCollector.mail(item): an IntakeSource of origin MAIL, removed after storing, with the
   hints, presets and the provenance of its mail ([[herkunft]]).

Every attachment left out here becomes an entry of the list 'nicht aufgenommen' in
collector.not_filed (one per attachment, from the index data - name, size, type; nothing extracted
for it, no sha256; MailAttachmentPlace builds the same provenance an extract gets): excluded sender
('absender', the attachments the counts name), a type nothing reads ('dateityp', text with the hint),
a type left out on purpose ('keine_unterlage', 'bild' for GIF/ICO), image not asked for / small
('bild'), boilerplate ('beipack'), left out by Gunnar's --ohne-anhang / --nur-anhang ('zurueckgehalten'), every wanted attachment of a mail that cannot be read
('nicht_lesbar'; 'fehler' for a file error), a wanted one the extraction did not deliver
('nicht_lesbar'), and a file judged unwanted after extraction. The counts above stay as they are."""
from __future__ import annotations

import dataclasses
import logging
from pathlib import Path

from ...mail.mail_error import MailError
from ...mail.mail_extractor import MailExtractor
from ...mail.search_hit import SearchHit
from ..documents_error import DocumentsError
from ..intake.intake_source import IntakeSource
from ..intake.source_collector import SourceCollector
from ..mail_inbox_item import MailInboxItem
from ..notfiled.excluded_sources import ExcludedSources
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_reason import NotFiledReason
from .address_exclusion import AddressExclusion
from .attachment_filter import AttachmentFilter
from .folder_exclusion import FolderExclusion
from .mail_attachment_place import MailAttachmentPlace
from .mail_failure import MailFailure
from .mail_run_report import MailRunReport
from .mail_staging import MailStaging
from .sender_exclusion import SenderExclusion

log = logging.getLogger("papierkram.documents.mailsource")


class MailAttachmentStager:
    EXCLUDED = "von Gunnar ausgeschlossen"         # the verdict (and skip reason) of an excluded attachment
    MISSING = ("nicht in der Mail gefunden - die Mail hat sich seit dem Mail-Index geändert; "
               "'papierkram mail index' ausführen und erneut starten")

    def __init__(self, extractor: MailExtractor, staging: MailStaging, attachment_filter: AttachmentFilter,
                 exclusion: SenderExclusion, collector: SourceCollector, report: MailRunReport,
                 addresses: AddressExclusion = AddressExclusion(()),
                 mail_addresses: dict[str, set[str]] | None = None,
                 excluded_sources: ExcludedSources | None = None,
                 folders: FolderExclusion = FolderExclusion(()),
                 mail_places: dict[str, tuple[tuple[str, str], ...]] | None = None):
        self.extractor = extractor
        self.staging = staging
        self.filter = attachment_filter
        self.exclusion = exclusion
        self.collector = collector
        self.report = report
        self.addresses = addresses
        self.mail_addresses = mail_addresses or {}     # message key -> sender, To, Cc (addresses_by_key)
        self.excluded_sources = excluded_sources or ExcludedSources()
        self.folders = folders
        self.mail_places = mail_places or {}           # message key -> (account, folder) live copies (places_by_key)

    def stage(self, hit: SearchHit) -> list[IntakeSource]:
        report = self.report
        place = MailAttachmentPlace(hit)
        excluded = [self.excluded_sources.by_key(key) for key in place.source_keys()]
        verdicts = [self.EXCLUDED if x is not None else self.filter.reason(a["filename"], a["content_type"], a["size"])
                    for a, x in zip(hit.attachments, excluded)]
        if any(excluded):       # listed once, before anything else; never wanted, so never read
            report.skip(self.EXCLUDED, verdicts.count(self.EXCLUDED))
            self._left_out(place, [(NotFiledReason.EXCLUDED, x.text()) if x is not None else None for x in excluded])
        wanted = verdicts.count(None)
        address = self.addresses.match(self.mail_addresses.get(hit.message_id, {hit.from_addr}))
        if address:
            report.mails_address_excluded += 1
            report.skip(MailRunReport.EXCLUDED_ADDRESS, wanted + verdicts.count(AttachmentFilter.BOILERPLATE))
            self._left_out(place, [(NotFiledReason.SENDER, f"{MailRunReport.EXCLUDED_ADDRESS} ({address})")
                                   if v is None or v == AttachmentFilter.BOILERPLATE else None for v in verdicts])
            return []
        if self.folders.match(self.mail_places.get(hit.message_id, ())) is not None:
            report.mails_folder_excluded += 1
            return []
        if self.exclusion.match(hit.from_addr):
            report.mails_excluded += 1
            report.skip(MailRunReport.EXCLUDED_SENDER, wanted + verdicts.count(AttachmentFilter.BOILERPLATE))
            self._left_out(place, [(NotFiledReason.SENDER, f"{MailRunReport.EXCLUDED_SENDER} ({hit.from_addr})")
                                   if v is None or v == AttachmentFilter.BOILERPLATE else None for v in verdicts])
            return []
        for attachment, reason in zip(hit.attachments, verdicts):
            if reason == AttachmentFilter.BOILERPLATE:
                report.boilerplate.append(self._boilerplate_name(attachment["filename"], hit.id))
            elif reason is not None and reason != self.EXCLUDED:
                report.skip(reason)
        self._left_out(place, [None if v is None or v == self.EXCLUDED
                               else self.filter.not_filed(place.name(a), a["content_type"], v)
                               for a, v in zip(hit.attachments, verdicts)])
        if not wanted:
            report.mails_without += 1
            return []
        judged = {key: v for key, v in zip(place.keys(), verdicts) if v is not None}
        seen: dict[str, int] = {}
        try:
            files = self.extractor.extract(hit.id, self.staging.path, eml=False, attachments=True)
            sources = [s for s in (self._source(f, seen, judged) for f in files) if s is not None]
        except (MailError, DocumentsError) as e:
            log.warning("mail %d not staged: %s", hit.id, e)
            return self._failed(hit, place, verdicts, str(e), NotFiledReason.UNREADABLE, f"Mail nicht lesbar ({e})")
        except Exception as e:      # noqa: BLE001 - a file error of one mail never ends the run (listed below)
            log.error("mail %d not staged", hit.id, exc_info=e)
            text = f"{type(e).__name__}: {e}"
            return self._failed(hit, place, verdicts, text, NotFiledReason.ERROR, f"Mail nicht bereitgestellt ({text})")
        extracted = {(name, n) for name, count in seen.items() for n in range(1, count + 1)}
        self._left_out(place, [(NotFiledReason.UNREADABLE, self.MISSING) if v is None and key not in extracted
                               else None for key, v in zip(place.keys(), verdicts)])
        report.mails_read += 1
        domain = SenderExclusion.domain(hit.from_addr)
        report.domains.update({source.path: domain for source in sources})
        return sources

    def _failed(self, hit: SearchHit, place: MailAttachmentPlace, verdicts: list[str | None], failure: str,
                reason: NotFiledReason, text: str) -> list[IntakeSource]:
        """a mail that could not be staged: named in the report, every wanted attachment on the list
        (the index's verdicts), its staging folder dropped; the run goes on"""
        self.report.failures.append(MailFailure.of(hit, failure))
        self._left_out(place, [(reason, text) if v is None else None for v in verdicts])
        try:
            self.staging.discard(hit.id)
        except (DocumentsError, OSError) as e:      # the run's folder goes at its end (MailStaging)
            log.warning("staging folder of mail %d kept for now: %s", hit.id, e)
        return []

    def _left_out(self, place: MailAttachmentPlace, reasons: list) -> None:
        self.collector.not_filed.extend(place.entries(reasons))

    def _source(self, file: Path, seen: dict[str, int], judged: dict[tuple[str, int], str]) -> IntakeSource | None:
        """seen: per attachment name, how many of that name this mail had so far (NotFiledKey);
        judged: the index's verdicts on the unwanted attachments, by (name, same_name_index)"""
        item = MailInboxItem.load(file)
        name = item.original_name or file.name
        seen[name] = seen.get(name, 0) + 1
        if (name, seen[name]) in judged:
            self._remove(file, item)                       # counted and listed from the index already
            return None
        reason = self.filter.reason(name, item.content_type, file.stat().st_size)
        if reason is not None:
            entry = self._boilerplate_name(name, file.parent.name)
            if reason == AttachmentFilter.BOILERPLATE and entry not in self.report.boilerplate:
                self.report.boilerplate.append(entry)     # the index named it otherwise
            log.info("%s: not wanted after extraction (%s) - removed from staging", file.name, item.content_type)
            listed, text = self.filter.not_filed(name, item.content_type, reason)
            self.collector.not_filed.append(NotFiledEntry.of_path(
                item.provenance(), file, listed, text, same_name_index=seen[name]))
            self._remove(file, item)
            return None
        staged = self.filter.staged_name(file.name, item.content_type)
        if staged != file.name:
            item = MailInboxItem.load(self._rename(file, item.sidecar, staged))
        return dataclasses.replace(self.collector.mail(item), same_name_index=seen[name])

    @staticmethod
    def _remove(file: Path, item: MailInboxItem) -> None:
        file.unlink()
        item.sidecar.unlink(missing_ok=True)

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
