"""Stage 'ablegen' of 'scan lauf' (no API): every planned document with a cached header for exactly its
pages and not filed yet becomes one archived document. Its PDF is assembled from the raw feeds
(DocumentAssembler, staged in scan/ablage/), its TranscriptionResult made from the page cache (transcript with
'<!-- Seite N -->') and the cached header (cost = every paid call on its pages plus the header call, each at
its own model's price), and it goes through the archive's own Intake as a prepared source (ScanIntake):
provenance 'scan' per feed with its pages, chunk label (or 'offen'), scan note. After the intake the filing
state goes into the plan at once (archive sha256, path, pages as filed, label written); the staged PDF goes.

Settled states, never retried in a loop: 'gespeichert', 'schon im Archiv' (same bytes - the label then comes
from the stage 'bereich'), 'entfernt' (Gunnar removed that content earlier: recorded with an empty path).
A failure is named per document; it stays unfiled and is tried again by the next run.

Blocked feeds (never read by a model) are filed as local documents without transcript (BlockedFeedFiling):
one per run of pages between separator slips, pages the local detector calls leer_sicher left out. They enter
the plan as filed documents of their own, so every page stays accounted for.

A document changed by hand after filing (plan pages differ from the filed pages, filing.current False): the new
one is filed, then the old one is taken out through DocumentRemoval with the reason 'Scan-Stapel neu gruppiert'
(Gunnar's own fix command asked for it; the removal record keeps the old bytes from coming back)."""
from __future__ import annotations

import datetime as dt
import logging
from dataclasses import replace

from ...archive.archive_session import ArchiveSession
from ...archive.provenance import Provenance
from ...intake.intake_file_result import IntakeFileResult
from ...intake.intake_presets import IntakePresets
from ...intake.intake_source import IntakeSource
from ...removal.document_removal import DocumentRemoval
from ...transcription.transcription_usage import TranscriptionUsage
from ..grouping.filing_state import FilingState
from ..grouping.plan_document import PlanDocument
from ..scan_report import ScanReport
from ..scan_run_context import ScanRunContext
from .blocked_feed_filing import BlockedFeedFiling
from .document_assembler import DocumentAssembler
from .filing_report import FilingReport
from .header_cache import HeaderCache
from .plan_view import PlanView
from .planned_pages import PlannedPages
from .scan_intake import ScanIntake
from .scan_note import ScanNote

log = logging.getLogger("papierkram.documents.scan")


class FilingStage:
    name = "ablegen"
    REPLACED = "Scan-Stapel neu gruppiert"

    def __init__(self, run: ScanRunContext):
        self.rc = run
        self.store = run.store
        self.cache = HeaderCache(run.store.paths)
        self.assembler = DocumentAssembler(run.store)
        self.report = FilingReport(self.name)

    def run(self, report: ScanReport) -> None:
        report.stage_reports[self.name] = self.report
        view = PlanView(self.store, self.rc.settings.separator_side)
        intake = ScanIntake(self.rc.ctx)
        staged = []
        try:
            batch: list[tuple[PlanDocument, PlannedPages, IntakeSource]] = []
            for doc in list(view.plan.documents):
                item = self._prepare(view, doc)
                if item is None:
                    continue
                staged.append(item[2].path)
                batch.append(item)
                if len(batch) >= ScanIntake.BATCH:
                    self._file(view, intake, batch)
                    batch = []
            self._file(view, intake, batch)
            BlockedFeedFiling(self, view, intake, staged).run()
        finally:
            for path in staged:
                path.unlink(missing_ok=True)

    # --- one planned document ------------------------------------------------------------------------
    def _prepare(self, view: PlanView, doc: PlanDocument):
        if doc.filing is not None and doc.filing.current:
            self.report.counts["schon abgelegt"] += 1
            return None
        pages = view.pages(doc)
        if not len(pages):
            return None
        if pages.blocked:
            if doc.filing is None:
                self.report.count("gesperrt im Plan", doc.ref, "enthält Seiten eines gesperrten Stapels - "
                                  "wird mit dem Stapel lokal abgelegt, nicht als Plan-Dokument")
            return None
        entry = self.cache.get(doc.header_key)
        if entry is None or entry.pages != pages.hashes:
            self.report.count("wartet auf Kopf", doc.ref, "noch kein Kopf für genau diese Seiten")
            return None
        if pages.unread:
            self.report.count("wartet auf Lesung", doc.ref, "Seiten ungelesen: " + ", ".join(pages.unread))
            return None
        path = self.assembler.assemble(pages.assembly(), self.store.paths.staging / f"{doc.ref}.pdf")
        usage = TranscriptionUsage.total(pages.usages() + [entry.usage_record])
        result = entry.to_result(pages.transcript(), len(pages), usage, pages.reader_model() or entry.model)
        label = view.accounting.chunks.label(doc.nr)
        open_ = label.open or not label.code
        presets = IntakePresets(bereich="" if open_ else label.code, bereich_text="" if open_ else label.text,
                                bereich_offen=open_, scan_hinweis=ScanNote.of(doc, pages))
        source = IntakeSource(path, IntakeSource.FILE, remove_after=False, original_name=self.name_of(pages),
                              presets=presets, prepared=result, **self.provenance(pages))
        return doc, pages, source

    def provenance(self, pages: PlannedPages) -> dict:
        entries = [Provenance.scan(feed.file, PlannedPages.page_text(numbers), self.scanned(feed))
                   for feed, numbers in pages.feed_pages()]
        return {"provenance": entries[0], "more_provenance": tuple(entries[1:])}

    @staticmethod
    def scanned(feed) -> dt.datetime | None:
        try:
            return dt.datetime.fromisoformat(feed.scanned)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def name_of(pages: PlannedPages) -> str:
        """'Scan2026-12-01_101500 S3-5+7.pdf' - the first feed and its pages (more feeds: '+ N Stapel')"""
        parts = pages.feed_pages()
        feed, numbers = parts[0]
        stem = feed.file.rsplit(".", 1)[0]
        more = f" + {len(parts) - 1} Stapel" if len(parts) > 1 else ""
        return f"{stem} S{PlannedPages.page_text(numbers).replace(',', '+')}{more}.pdf"

    # --- intake and the plan ---------------------------------------------------------------------------
    def _file(self, view: PlanView, intake: ScanIntake, batch) -> None:
        if not batch:
            return
        results = intake.file([source for _, _, source in batch])
        replaced = []
        for (doc, pages, source), result in zip(batch, results):
            state = self.settle(doc.ref, result, pages.hashes, source.presets.bereich)
            if state is None:
                continue
            old = doc.filing
            view.put(replace(view.plan.document(doc.nr), filing=state))
            if old is not None and old.path and old.sha256 != state.sha256:
                replaced.append((doc.ref, old))
        if replaced:
            self._remove_old(replaced)

    def settle(self, ref: str, result: IntakeFileResult, pages: tuple[str, ...], area: str) -> FilingState | None:
        """the filing state of a settled intake result (None: failed or waiting - named, tried again later)"""
        if result.status == IntakeFileResult.STORED:
            self.report.count("abgelegt", ref, f"{result.stored_path} - {result.title}")
            return FilingState(result.sha256, result.stored_path or "", pages, area=area)
        if result.status == IntakeFileResult.KNOWN:
            self.report.count("schon im Archiv", ref, f"gleiche Datei schon im Archiv: {result.stored_path or ''}")
            current = self._archived_label(result.sha256)
            return FilingState(result.sha256, result.stored_path or self._path_of(result.sha256), pages, area=current)
        if result.removed:
            self.report.count("entfernt", ref, "Gunnar hat diesen Inhalt früher entfernt - nicht wieder abgelegt")
            return FilingState(result.sha256 or "", "", pages, area="")
        if result.status == IntakeFileResult.WAITING:
            self.report.count("wartet", ref, result.note or result.wait_reason or "wartet")
            return None
        self.report.count("fehlgeschlagen", ref, result.reason or result.status)
        return None

    def _archived_label(self, sha256: str | None) -> str:
        found = ArchiveSession(self.rc.ctx, quiet=True).store.find(sha256) if sha256 else None
        return found.header.bereich if found is not None else ""

    def _path_of(self, sha256: str | None) -> str:
        found = ArchiveSession(self.rc.ctx, quiet=True).store.find(sha256) if sha256 else None
        return found.index_path if found is not None else ""

    def _remove_old(self, replaced: list[tuple[str, FilingState]]) -> None:
        session = ArchiveSession(self.rc.ctx, quiet=True)
        removal = DocumentRemoval(session, dt.date.today())
        documents = session.repo.by_shas([old.sha256 for _, old in replaced])
        if not documents:
            return
        removal.remove(removal.plan(documents), self.REPLACED, DocumentRemoval.user(), dt.datetime.now())
        gone = {d.sha256 for d in documents}
        for ref, old in replaced:
            if old.sha256 in gone:
                self.report.count("ersetzt", ref, f"altes Dokument {old.path} entfernt ({self.REPLACED})")
