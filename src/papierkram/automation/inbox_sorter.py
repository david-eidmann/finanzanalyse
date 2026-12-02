"""The way of every file of the inboxes ('papierkram eingang'): banking first, then the archive.

1. collect (documents' SourceCollector, so every inbox rule of the intake holds - ignored names, named
   sub-folders, lokal/ local): the quick inbox (files directly in it, its lokal/ at any depth), the files
   directly in daten/inbox/, the drop zone daten/inbox/dokumente/ and its lokal/;
2. a raw scanner feed (documents' ScanFeedRecognition: [scan] muster, only full-page images) never goes to
   the intake as one document: it stays where it is, named as its own way - 'papierkram scan lauf' takes it;
3. ask banking about each file (BankFileRecognition, its public entry point): a bank file is imported
   (InboxImport.import_one: removed only after the import is committed and the raw-file archive holds the
   same bytes) or - when banking cannot import it, or the import refuses it - stays where it is, named.
   It never goes to the archive, whatever the import says. A file that cannot even be read stays too;
4. every other file goes to the document intake as the source the collector made of it (moved: removed
   only after SourceRelease checked the stored original), with every rule of the intake - its bank rule
   (fail closed) first of all, the release list, the private names, ZIP archives, the types, the budget,
   the list 'nicht aufgenommen'. What the intake does not store stays where it is.

The preview (dry_run) asks banking the same and previews the import (ImportService.preview) - nothing is
imported, moved or sent; the intake runs as its own preview. Nothing here copies the logic of either side."""
from __future__ import annotations

import logging
from pathlib import Path

from ..banking.bank_file_recognition import BankFileRecognition
from ..banking.import_service import ImportService
from ..banking.inbox_import import InboxImport
from ..core.quick_inbox import QuickInbox
from ..documents.intake.intake_source import IntakeSource
from ..documents.intake.source_collector import SourceCollector
from ..documents.scan.scan_feed_recognition import ScanFeedRecognition
from .inbox_bank_file import InboxBankFile

log = logging.getLogger("papierkram.automation.inbox")


class InboxSorter:
    def __init__(self, ctx, collector: SourceCollector, dry_run: bool,
                 recognition: BankFileRecognition | None = None, scans: ScanFeedRecognition | None = None):
        self.ctx = ctx
        self.collector = collector
        self.dry_run = dry_run
        self.recognition = recognition or BankFileRecognition()
        self.scans = scans or ScanFeedRecognition.of_config(ctx.config)
        self._service: ImportService | None = None

    @property
    def quick_inbox(self) -> Path | None:
        return self.collector.quick_inbox

    def ensure_folders(self) -> None:
        """a real run creates the drop zones it reads (the quick inbox with lokal/, inbox/dokumente/lokal/)"""
        self.collector.ensure_zone()
        if self.quick_inbox is not None:
            QuickInbox.local(self.quick_inbox).mkdir(parents=True, exist_ok=True)

    def collect(self) -> list[IntakeSource]:
        return self.collector.quick() + self.collector.bank_inbox() + self.collector.drop_zone()

    def split_scans(self, sources: list[IntakeSource]) -> tuple[list[Path], list[IntakeSource]]:
        """(the raw scanner feeds - they stay for 'scan lauf' -, every other source)"""
        scans, rest = [], []
        for source in sources:
            (scans if self.scans.is_feed(source.path) else rest).append(source)
        return [s.path for s in scans], rest

    def split(self, sources: list[IntakeSource]) -> tuple[list[InboxBankFile], list[IntakeSource]]:
        """(the files banking recognised or that cannot be read, the sources for the intake)"""
        bank, documents = [], []
        for source in sources:
            try:
                verdict = self.recognition.of(source.path)
            except OSError as e:
                log.warning("%s: not readable for the bank check (%s)", source.path, e)
                bank.append(InboxBankFile(source.path, None, error=f"nicht lesbar ({e.strerror or type(e).__name__}) "
                                                                     "- bleibt liegen, nichts gesendet"))
                continue
            if verdict.is_bank_file:
                bank.append(InboxBankFile(source.path, verdict))
            else:
                documents.append(source)
        return bank, documents

    def bank(self, files: list[InboxBankFile]) -> None:
        """import (or preview) every importable bank file; the others stay with banking's reason"""
        for item in files:
            if item.verdict is None or item.verdict.kind != item.verdict.IMPORTABLE:
                continue
            if self.dry_run:
                item.result = self.service.preview(item.path)
                continue
            try:
                item.result = InboxImport.import_one(self.service, item.path)
            except OSError as e:     # the archive copy is missing or differs: the file stays
                log.warning("%s: bank import not settled (%s)", item.path, e)
                item.error = f"{e} - bleibt liegen"

    @property
    def service(self) -> ImportService:
        if self._service is None:
            self._service = ImportService(self.ctx.database, self.ctx.data_dir)
        return self._service
