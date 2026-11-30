"""The intake pipeline - the one way a document gets into the archive (design_wave2 'C1').

First pass (IntakePlanner), read-only, per source: hash -> already in the store? -> a twin of an
earlier source? -> type, size, pages, text layer -> bank statement guard (files for the API) ->
same text as an archived document or an earlier source (a version, no API call) -> API limits ->
--limit. A missing API key aborts after this pass, before the first file is touched, when any file
needs the API. --dry-run stops after this pass and previews: what is archived already, what is
text-identical, what is new with pages and estimated cost, how much of it fits the budget, what
would fail, the refused bank statements - and what the archive has cost so far. It sends nothing
and stores nothing; it only refreshes the list 'nicht aufgenommen' with what is certain (NotFiledRun).

Every run ends by recording the sources it did not archive on the list 'nicht aufgenommen' -
the callers' pre-intake drops (left_out) and its own results - in a finally (NotFiledRun).

Second pass (IntakeScheduler + IntakeStep), only under the run lock (ArchiveRunLock: a second
archive-writing run stops with a named error before anything is planned): the calls run on up to `parallel` worker threads (only
Transcriber.transcribe there); storing happens on the main thread, one file at a time, in planned
order. A failure is named, the source stays where it is, the run goes on - also an unexpected
exception (its type and message in the report, the traceback in the log), so one damaged file never
blocks the rest. A refused key (401/403), IntakeScheduler.MAX_API_ERRORS API errors in a row and
Ctrl+C stop the run: what is stored stays stored, the calls in flight are still stored, the rest is
not tried (IntakeReport.aborted). The budget - --budget USD, else RunBudget.DEFAULT_USD: no run
without a cap - stops sending before the estimate of the next file would cross it
(IntakeReport.budget_stop); a second run continues, the stored files are found by their hash.
- already in the store: no transcription; explicit presets (--akte, --tag) and the place of
  discovery are merged into its sidecar, the takeover's never (what Gunnar corrected stays);
- otherwise: transcribe (transcriber_for, the last gate: local for lokal sources and for anything
  below inbox/dokumente/lokal/, the bank statement guard once more for the API - checked right
  before the transcriber is chosen; API calls retried with back-off, a long PDF in page ranges -
  TranscriberStack: RangedTranscriber(RetryingTranscriber(ClaudeTranscriber)), the run budget asked
  between the calls of one document) ->
  sidecar (model values, fingerprints, then presets and matched Akten on top; herkunft, textabdruck)
  -> DocumentStore.add (copy, re-hash, sidecar written and read back) -> index refreshed;
- then SourceRelease: a source that leaves its place is deleted only after the stored original
  was re-hashed, the sidecar read back and the index holds the document - and never outside
  daten/inbox/ unless the caller asked for it ('akten add --verschieben')."""
from __future__ import annotations

import datetime as dt
import logging
import sqlite3
from decimal import Decimal
from pathlib import Path
from typing import Callable

from ...banking.repository import BankingRepository
from ...core.errors import FinanzError
from ..archive.archive_repository import ArchiveRepository
from ..archive.archive_session import ArchiveSession
from ..archive.deadline_list import DeadlineList
from ..archive.document_store import DocumentStore
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.paid_failures import PaidFailures
from ..transcription.errors import ApiKeyMissingError, UnreadableDocumentError
from ..transcription.ranged_transcriber import Gate
from ..transcription.model_catalog import ModelCatalog
from ..transcription.transcriber import Transcriber
from ..transcription.transcriber_factory import TranscriberFactory
from ..versions.version_linker import VersionLinker
from .akte_matcher import AkteMatcher
from .archive_cost import ArchiveCost
from .archive_run_lock import ArchiveRunLock
from .bank_copies import BankCopies
from .bank_statement_guard import BankStatementGuard
from .cost_estimate import CostEstimate
from .header_builder import HeaderBuilder
from .intake_error import IntakeError
from .intake_file_result import IntakeFileResult
from .intake_planner import IntakePlanner
from .intake_progress import IntakeProgress
from .intake_report import IntakeReport
from .intake_scheduler import IntakeScheduler
from .intake_source import IntakeSource
from .intake_step import IntakeStep
from .not_filed_run import NotFiledRun
from .planned_source import PlannedSource
from .run_budget import RunBudget
from .source_location import SourceLocation
from .source_rules import SourceRules
from .transcriber_stack import TranscriberStack

log = logging.getLogger("finanzanalyse.documents.intake")


class Intake:
    MAX_PARALLEL = 8

    def __init__(self, ctx, model: str | None = None, limit: int | None = None, dry_run: bool = False,
                 quiet: bool = False, today: dt.date | None = None, budget: Decimal | None = None,
                 parallel: int = 1, progress: Callable[[str], None] | None = None,
                 sleep: Callable[[float], None] | None = None, retry_paid: bool = False):
        if limit is not None and limit < 0:
            raise IntakeError(f"--limit {limit}: 0 oder mehr erwartet")
        if budget is not None and budget < 0:
            raise IntakeError(f"--budget {budget}: 0 oder mehr USD erwartet")
        self.budget_given = budget is not None       # else the default cap of every run (RunBudget.DEFAULT_USD)
        budget = RunBudget.DEFAULT_USD if budget is None else budget
        if not 1 <= parallel <= self.MAX_PARALLEL:
            raise IntakeError(f"--parallel {parallel}: 1 bis {self.MAX_PARALLEL} erwartet")
        self.ctx = ctx
        self.model = ModelCatalog.check_selectable(model) if model else None
        self.limit = limit
        self.dry_run = dry_run
        self.quiet = quiet
        self.today = today or dt.date.today()
        self.budget = budget
        self.parallel = parallel
        self.progress = progress
        self.sleep = sleep                  # the back-off's sleep (tests inject one that does not wait)
        self.retry_paid = retry_paid        # --nochmal: send contents again that failed after a paid call
        self.store = DocumentStore(ctx.data_dir)
        self.location = SourceLocation(ctx.data_dir)
        self.rules = SourceRules.load(ctx)
        self.guard = BankStatementGuard(self.rules)
        self.bank_copies = BankCopies(BankingRepository(ctx.database))
        self.paid_failures = PaidFailures(ctx.database)
        self._output_tokens_limit: int | None = None
        self._transcribers: dict[bool, Transcriber] = {}

    # --- run -----------------------------------------------------------------------------------------
    def run(self, sources: list[IntakeSource], notes: list[str] | None = None,
            boilerplate: list[str] | None = None, left_out: list[NotFiledEntry] | None = None) -> IntakeReport:
        """boilerplate: what the caller left out as Beipack (BoilerplateNames) - reported as a group;
        left_out: the caller's entries for the list 'nicht aufgenommen' (sources dropped before the
        intake) - written with the run's own at its end (NotFiledRun), also when the run is aborted"""
        report = IntakeReport(dry_run=self.dry_run, notes=list(notes or []), budget=self.budget,
                              budget_default=not self.budget_given, boilerplate=list(boilerplate or []))
        not_filed = NotFiledRun(self, left_out)
        planned: list[PlannedSource] = []
        if self.dry_run:
            try:
                planned += IntakePlanner(self, ArchiveRepository(self.ctx.database)).plan(sources)
                self._apply_limit(planned)
                report.results = self._dry(planned)
                cost = ArchiveCost(self.ctx.database)
                report.archive_cost_usd, report.archive_failed_usd = cost.total(), cost.failed_usd
                return report
            finally:        # nothing sent, nothing stored - only the list is refreshed (certain states)
                report.not_filed = not_filed.record(sources, planned, real_run=False)
        with ArchiveRunLock(self.ctx.data_dir):         # one archive-writing run per data dir
            try:
                return self._run_locked(report, sources, planned)
            finally:        # under the lock; an aborted run records what it knows
                report.not_filed = not_filed.record(sources, planned, real_run=True)

    def _run_locked(self, report: IntakeReport, sources: list[IntakeSource],
                    planned: list[PlannedSource]) -> IntakeReport:
        """planned: filled here (the caller records it, also when this raises)"""
        session = ArchiveSession(self.ctx, quiet=self.quiet)
        planned += IntakePlanner(self, session.repo).plan(sources)
        self._apply_limit(planned)
        needs_api = any(p.needs_api for p in planned)
        estimate = None
        if needs_api:
            estimate = CostEstimate(self.transcriber(local=False).model)   # a missing key stops here
            for p in planned:
                if p.needs_api:
                    p.result.estimated_usd = estimate.of(p.charged_pages, p.calls)
        budget = RunBudget(self.budget if needs_api else None, estimate)
        catalog = session.catalog
        step = IntakeStep(self, session, HeaderBuilder(catalog, self.today, session.repo.tag_spellings()),
                          AkteMatcher(self.ctx.database), catalog.descriptions(), self._takeover_akten(planned))
        progress = IntakeProgress(self.progress, len(planned)) if self.progress is not None else None
        scheduler = IntakeScheduler(self, step, budget, self.parallel, progress)
        scheduler.run(planned)
        report.results = [p.result for p in planned]
        report.aborted = scheduler.abort_reason
        report.budget_stop = budget.stop_text
        report.retries = TranscriberStack.retries(self._transcribers.get(False))
        stored = [r.sha256 for r in report.results if r.status == IntakeFileResult.STORED]
        report.versions = VersionLinker(session).after_intake(stored)   # lists possible versions, never links
        report.deadlines =DeadlineList.for_intake(session.repo.by_shas(stored), self.today)
        return report

    def transcriber_for(self, source: IntakeSource, local_text: str | None = None,
                        locally_unreadable: bool = False, gate: Gate | None = None) -> Transcriber:
        """the transcriber of this source - the last gate before anything is sent: a source below
        inbox/dokumente/lokal/ or marked local gets the local one, or nothing at all (a PDF the local
        reader cannot open cannot be transcribed locally: refused); a source for the API passes the
        bank statement guard once more (local_text: its local text layer, locally_unreadable: see
        FileInspection). gate: asked between the calls of a document in page ranges (RunBudget.gate)"""
        if self.location.in_local_zone(source.path) and not source.local:
            raise IntakeError(f"{source.path.name}: liegt unter inbox/dokumente/lokal/ und darf nicht an die "
                              "API - nichts gesendet")
        if source.local and locally_unreadable:
            raise self.not_local(source.path.name)
        if not source.local:
            self.guard.check(source.path, local_text, source.original_name, locally_unreadable)
        transcriber = self.transcriber(source.local)
        if source.local and transcriber.source != "lokal":
            raise IntakeError(f"{source.path.name}: darf nicht an die API - kein lokaler Transkribierer, "
                              "nichts gesendet")
        return TranscriberStack.gated(transcriber, gate)

    @staticmethod
    def not_local(name: str) -> UnreadableDocumentError:
        """a local source whose PDF the local reader cannot open: no local transcript is possible, and
        it never goes to the API"""
        return UnreadableDocumentError(f"{name}: PDF lässt sich lokal nicht lesen - ohne Textschicht ist keine "
                                       "lokale Abschrift möglich; nichts gesendet (die Datei geht nie an die API)")

    @property
    def output_tokens_limit(self) -> int:
        """[dokumente] max_output_tokens: the most one API answer may hold (read when first needed)"""
        if self._output_tokens_limit is None:
            self._output_tokens_limit = TranscriberFactory.max_output_tokens(self.ctx)
        return self._output_tokens_limit

    def transcriber(self, local: bool) -> Transcriber:
        """one transcriber per route for the whole run (the factory is the seam tests patch); the
        API one in page ranges with retries per call (TranscriberStack, shared by all worker threads;
        its ranges planned with output_tokens_limit, the same number the planner uses)"""
        if local not in self._transcribers:
            created = TranscriberFactory.create(self.ctx, self.model, local)
            if not local:
                created = TranscriberStack.api(created, self.output_tokens_limit, sleep=self.sleep)
            self._transcribers[local] = created
        return self._transcribers[local]

    # --- first pass helpers --------------------------------------------------------------------------
    @staticmethod
    def _takeover_akten(planned: list[PlannedSource]) -> dict[str, tuple[str, ...]]:
        """per content hash, the Akten of all takeover sources with that content in this run (the same
        file in two Akten folders): a document stored new in this run gets all of them"""
        akten: dict[str, list[str]] = {}
        for p in planned:
            if p.source.origin == IntakeSource.AKTE and p.sha256:
                akten.setdefault(p.sha256, []).extend(p.source.presets.akten)
        return {sha: tuple(dict.fromkeys(keys)) for sha, keys in akten.items() if keys}

    def _apply_limit(self, planned: list[PlannedSource]) -> None:
        """--limit N: at most N calls (versions and twins need none)"""
        if self.limit is None:
            return
        count = 0
        for p in planned:
            if p.needs_call:
                count += 1
                if count > self.limit:
                    p.waiting = True
                    p.result.status, p.result.wait_reason = IntakeFileResult.WAITING, IntakeFileResult.WAIT_LIMIT

    def _dry(self, planned: list[PlannedSource]) -> list[IntakeFileResult]:
        """the preview: statuses as the run would set them, the estimates, --budget applied in order"""
        S = IntakeFileResult
        key_problem = None
        estimate = None
        if any(p.needs_api for p in planned):
            try:
                TranscriberFactory.key_source().read()      # only: is there one? never shown
            except ApiKeyMissingError as e:
                key_problem = str(e)
            estimate = CostEstimate(TranscriberFactory.chosen_model(self.ctx, self.model))
        spent, stopped = Decimal(0), False
        for p in planned:
            r = p.result
            if p.waiting:
                r.preview = S.P_WAIT
                continue
            if p.existing is not None:
                r.status, r.stored_path, r.title = S.KNOWN, p.existing.index_path, p.existing.header.titel
                r.preview = S.P_KNOWN
                continue
            r.status, r.reason = S.CHECKED, p.error
            if p.error is not None:
                r.preview = S.P_TOO_LONG if r.too_long else S.P_PAID if r.paid_failure else S.P_FAIL
                continue
            if p.twin_of is not None:          # a provenance entry on the document its leader creates
                r.preview = S.P_TWIN
                continue
            if p.version_main or p.version_leader is not None:
                # the id the main will have: its sha256 (archived, or the leader of this run)
                r.version_of, r.preview = p.version_main or p.version_leader.sha256, S.P_VERSION
                continue
            r.preview = S.P_NEW
            if p.needs_api:
                r.estimated_usd = cost = estimate.of(p.charged_pages, p.calls)
                if stopped or spent + cost > self.budget:
                    stopped = True
                    r.status, r.wait_reason, r.preview = S.WAITING, S.WAIT_BUDGET, S.P_WAIT
                    continue
                spent += cost
                if key_problem:
                    r.reason, r.preview = key_problem, S.P_FAIL
        return [p.result for p in planned]

    # --- texts ---------------------------------------------------------------------------------------
    def shown(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.ctx.data_dir.root).as_posix()
        except ValueError:
            return str(path)

    @classmethod
    def failure(cls, error: Exception, path: Path) -> str:
        """the per-file failure text (reason); an unexpected exception is logged with its traceback"""
        text = cls.reason(error, path)
        if isinstance(error, (FinanzError, OSError, sqlite3.Error)):
            log.warning("intake failed: %s", text)
        else:
            log.error("intake failed unexpectedly: %s", text, exc_info=error)
        return text

    @staticmethod
    def reason(error: BaseException, path: Path) -> str:
        """the German text of a per-file failure, starting with the file name; an unexpected
        exception keeps its type and message"""
        if isinstance(error, FinanzError):
            text = str(error)
        elif isinstance(error, OSError):
            text = f"Dateifehler ({error.strerror or type(error).__name__})"
        elif isinstance(error, sqlite3.Error):
            text = f"Dokumentenindex nicht geschrieben ({type(error).__name__}: {error})"
        else:
            text = (f"unerwarteter Fehler {type(error).__name__}: {error} - die Datei bleibt liegen; "
                    "Einzelheiten im Protokoll")
        return text if text.startswith(path.name) else f"{path.name}: {text}"
