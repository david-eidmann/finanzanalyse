"""The intake pipeline - the one way a document gets into the archive (design_wave2 'C1').

First pass (IntakePlanner), read-only, per source: hash -> already in the store? -> a twin of an
earlier source? -> type, size, pages, text layer -> bank statement guard (files for the API) ->
same text as an archived document or an earlier source (a version, no API call) -> API limits ->
--limit. A missing API key aborts after this pass, before the first file is touched, when any file
needs the API. --dry-run stops after this pass and previews: what is archived already, what is
text-identical, what is new with pages and estimated cost, how much of it fits the budget, what
would fail, the refused bank statements - and what the archive has cost so far. It sends nothing
and stores nothing; it only refreshes the list 'nicht aufgenommen' with what is certain (NotFiledRun).

Before the first pass, ZIP archives among the sources are unpacked into the run's own ZipStaging
(ZipExpansion; under the run lock for a real run, removed when the run ends - also a preview, an error,
Ctrl+C) and replaced by their members, which then pass every rule like any file. An archive leaves its
place only when every file in it ended stored, known or as Beipack (_release); one refused as a
whole (broken, password, over a limit, bank folder) and a member that failed before planning are
failed files of the run, a member left out on purpose is 'ausgelassen' (_zip_results).

Before the first pass, a source whose file name (a ZIP member: its member name and the archive's)
hits Gunnar's private name list (PrivateNames, settings.toml [privat] nur_lokal) becomes local - it
never reaches the API, and is named as its own group (IntakeSource/IntakeFileResult.private_name). The
content of a file is not checked against the list.

A source Gunnar excluded ('dokumente ausschliessen', ExclusionRecord: by its place before it is opened,
by its content once hashed) is left out at the first point that sees it - not unpacked, not read, not
sent, never retried (excluded_sources; 'ausgeschlossen' on the list, not a failure).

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
  daten/inbox/ unless the caller asked for it ('akten add --verschieben').

The bank rule is BankRule (the guard plus the checks of locally read types) in the planner and in
the last gate; the last gate checks the very request that is sent, so a locally read file (docx,
xlsx, csv ...) reaches the API only as a header-only call on a text that passed it. A file that is no
paper (NotPaperworkError) is 'ausgelassen' - named, on the list, never a failure."""
from __future__ import annotations

import contextlib
import datetime as dt
import logging
import sqlite3
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Callable

from ...banking.repository import BankingRepository
from ...core.errors import UserError
from ..archive.archive_repository import ArchiveRepository
from ..archive.archive_session import ArchiveSession
from ..archive.deadline_list import DeadlineList
from ..archive.document_store import DocumentStore
from ..notfiled.excluded_sources import ExcludedSources
from ..notfiled.exclusion_record import ExclusionRecord
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_reason import NotFiledReason
from ..notfiled.paid_failures import PaidFailures
from ..private_names import PrivateNames
from ..transcription.errors import ApiKeyMissingError
from ..transcription.ranged_transcriber import Gate
from ..transcription.model_catalog import ModelCatalog
from ..transcription.transcriber import Transcriber
from ..transcription.transcriber_factory import TranscriberFactory
from ..pseudonym.pseudonymiser import Pseudonymiser
from ..transcription.header_prompt import HeaderPrompt
from ..transcription.transcription_request import TranscriptionRequest
from ..versions.version_linker import VersionLinker
from .akte_matcher import AkteMatcher
from .archive_cost import ArchiveCost
from .archive_run_lock import ArchiveRunLock
from .bank_copies import BankCopies
from .bank_rule import BankRule
from .bank_statement_guard import BankStatementGuard
from .boilerplate_names import BoilerplateNames
from .cost_estimate import CostEstimate
from .failure_reason import FailureReason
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
from .source_release import SourceRelease
from .source_location import SourceLocation
from .source_rules import SourceRules
from .transcriber_stack import TranscriberStack
from .zip_expansion import ZipExpansion
from .zip_container import ZipContainer
from .zip_expansion_result import ZipExpansionResult
from .zip_staging import ZipStaging

log = logging.getLogger("papierkram.documents.intake")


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
        self.quick_inbox = ctx.quick_inbox          # its lokal/ is a local zone, its files may be released
        self.location = SourceLocation(ctx.data_dir, self.quick_inbox)
        self.rules = SourceRules.load(ctx)
        self.bank_copies = BankCopies(BankingRepository(ctx.database))
        self.guard = BankRule(BankStatementGuard(self.rules), self.bank_copies)     # the bank rule of every type
        self.paid_failures = PaidFailures(ctx.database)
        self.private_names = PrivateNames.from_config(ctx.config)    # file names on the list stay local
        self._excluded: ExcludedSources | None = None
        self._output_tokens_limit: int | None = None
        self._transcribers: dict[bool, Transcriber] = {}

    def excluded_sources(self) -> ExcludedSources:
        """the sources Gunnar excluded (ExclusionRecord, 'dokumente ausschliessen'), read once: every path
        of the intake asks it before it opens a source - the mail stager per attachment, ZipExpansion
        per archive and member, the planner per source; an unreadable record raises (fail closed)"""
        if self._excluded is None:
            self._excluded = ExclusionRecord(self.ctx.data_dir).blocking()
        return self._excluded

    # --- run -----------------------------------------------------------------------------------------
    def run_lock(self) -> contextlib.AbstractContextManager:
        """the run lock of a real run (ArchiveRunLock), nothing for a preview - a caller takes it before it
        collects its sources, so a busy lock stops the command before anything was looked at (the
        entries collected could not be written without it); run() takes it again (re-entrant)"""
        return contextlib.nullcontext() if self.dry_run else ArchiveRunLock(self.ctx.data_dir)

    def run(self, sources: list[IntakeSource], notes: list[str] | None = None,
            boilerplate: list[str] | None = None, left_out: list[NotFiledEntry] | None = None, *,
            excluded: tuple[str, ...] = (), boilerplate_names: BoilerplateNames | None = None) -> IntakeReport:
        """boilerplate: what the caller left out as Beipack (BoilerplateNames) - reported as a group;
        left_out: the caller's entries for the list 'nicht aufgenommen' (sources dropped before the
        intake) - written with the run's own at its end (NotFiledRun), also when the run is aborted.
        ZIP archives among the sources are unpacked first (ZipExpansion, into the run's ZipStaging) and
        replaced by their members; excluded (--ohne) and boilerplate_names (None: --mit-beipack or a
        command without them) apply to the members as in a folder walk"""
        report = IntakeReport(dry_run=self.dry_run, notes=list(notes or []), budget=self.budget,
                              budget_default=not self.budget_given, boilerplate=list(boilerplate or []))
        not_filed = NotFiledRun(self, left_out)
        planned: list[PlannedSource] = []
        with contextlib.ExitStack() as stack:
            # one archive-writing run per data dir (a preview: see NotFiledRun); held already when the
            # caller took run_lock() before collecting
            stack.enter_context(self.run_lock())
            staging = stack.enter_context(ZipStaging(self.ctx.data_dir))   # gone after the run, whatever happens
            try:
                zips = ZipExpansion(staging, self.rules, excluded, self.guard,
                                    self.excluded_sources()).expand(sources, boilerplate_names)
                originals: dict[int, IntakeSource] = {}
                sources = self._private_sources(zips.sources, originals)
                not_filed.add(zips.not_filed, [c.source.not_filed(FailureReason.NOT_TRIED, "").source_key
                                               for c in zips.containers if c.refusal is None])
                if self.dry_run:
                    planned += IntakePlanner(self, ArchiveRepository(self.ctx.database)).plan(sources)
                    self._apply_limit(planned)
                    report.results = self._dry(planned)
                    cost = ArchiveCost(self.ctx.database)
                    report.archive_cost_usd, report.archive_failed_usd = cost.total(), cost.failed_usd
                    report.notes.append(self.pseudonym_note())
                else:
                    self._run_locked(report, sources, planned)
                    self._release(zips, planned, report, originals)
                report.results += self._zip_results(zips)
                report.notes += self._zip_notes(zips)
                return report
            finally:        # a preview records only certain states; a real run under its lock, also when aborted
                report.not_filed = not_filed.record(sources, planned, real_run=not self.dry_run)

    def pseudonym_note(self) -> str:
        """the preview's line about the text calls (documents/pseudonym): pseudonymised, how many terms -
        counts only"""
        pseudonymiser = Pseudonymiser.from_config(self.ctx.config)
        if pseudonymiser.broken:
            return (f"Textaufrufe: die Pseudonymisierung kann nicht laufen ({pseudonymiser.broken}) - jeder reine "
                    "Textaufruf würde abgelehnt (nichts gesendet).")
        return (f"Textaufrufe (Kopf lokal gelesener Dateien und Mail-Gespräche, .txt, Einordnung der Namen) gehen "
                f"pseudonymisiert an die API: {pseudonymiser.term_count} geschützte Begriffe ([pseudonym], [privat]) "
                "und die Muster (Mailadressen, IBAN, Telefon, Steuer- und Versicherungsnummern, lange Nummern).")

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
                    p.result.estimated_usd = p.estimated(estimate)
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

    # --- ZIP archives ---------------------------------------------------------------------------------
    def _private_sources(self, sources: list[IntakeSource], originals: dict[int, IntakeSource]) -> list[IntakeSource]:
        """a source for the API whose file name hits the private name list becomes local (private_name set);
        originals: id of the new source -> the one it replaces (a ZIP member is released by identity)"""
        if not self.private_names:
            return sources
        result = []
        for source in sources:
            # a mail conversation was decided on its whole text already (NameClassification)
            hit = None if source.local or source.is_mail_text else self.private_names.file_name_hit(
                source.original_name, *source.container.split(IntakeSource.IN_ARCHIVE))
            if hit is not None:
                changed = replace(source, local=True, private_name=hit.written)
                originals[id(changed)] = source
                log.info("%s: file name on the private name list - local only", source.path.name)
                source = changed
            result.append(source)
        return result

    def deduct(self, usd: Decimal) -> None:
        """calls paid before the intake in the same run (the name classification of 'dokumente mailtexte')
        come off the run's budget"""
        self.budget = max(Decimal(0), self.budget - usd)

    def _release(self, zips: ZipExpansionResult, planned: list[PlannedSource], report: IntakeReport,
                 originals: dict[int, IntakeSource] | None = None) -> None:
        """after a real run: an archive leaves its place (SourceRelease.release_container) only when every
        file in it ended stored or known (also as a twin) or as Beipack (ZipContainer.releasable); any
        other outcome keeps it - the next run finds the archived members by their hash"""
        S = IntakeFileResult
        originals = originals or {}
        status = {id(originals.get(id(p.source), p.source)): p.result.status for p in planned}
        settled = lambda member: status.get(id(member)) in (S.STORED, S.KNOWN)
        release = SourceRelease(ArchiveRepository(self.ctx.database), self.location)
        for c in zips.containers:
            if c.refusal is not None or not c.source.remove_after:
                continue
            name = self.shown(c.source.path)
            if not c.releasable(settled):
                report.notes.append(f"{name}: bleibt liegen - {c.unsettled(settled)} Datei(en) darin nicht abgelegt "
                                    "(Liste 'nicht aufgenommen'); der nächste Lauf erkennt die abgelegten am Inhalt")
                continue
            try:
                if release.release_container(c.source, c.sha256):
                    report.notes.append(f"{name}: entpackt, jede Datei abgelegt oder bewusst ausgelassen - entfernt")
            except (IntakeError, OSError) as e:
                report.notes.append(f"{name}: nicht entfernt ({self.reason(e, c.source.path)})")

    def _zip_results(self, zips: ZipExpansionResult) -> list[IntakeFileResult]:
        """what of the archives did not become a source, as files of the run: an archive refused as a
        whole and a member that failed (type, bank folder, broken, too deep) are failed files (a preview:
        would fail) - like a loose file of the drop zone; a member left out on purpose (Beipack, pattern,
        no paper) is 'ausgelassen', never a failure"""
        S = IntakeFileResult
        results = []
        for c in zips.containers:
            archive = self.shown(c.source.path)
            if c.refusal is not None:
                results.append(self._entry_result(c, c.refusal, archive, c.reason))
                continue
            for e in c.not_filed:
                inside = (e.provenance.anhang or e.provenance.pfad).split(IntakeSource.IN_ARCHIVE, 1)[-1]
                results.append(self._entry_result(c, e, f"{archive}{IntakeSource.IN_ARCHIVE}{inside}",
                                                  f"{e.name}: {e.reason_text}"))
        return results

    def _entry_result(self, c: ZipContainer, e: NotFiledEntry, shown: str, reason: str) -> IntakeFileResult:
        S = IntakeFileResult
        r = S(source=shown, origin=c.source.origin, route=c.source.route, reason=reason,
              bank_refused=e.reason == NotFiledReason.BANK, left_out=not e.failed,
              kind=e.file_type.lstrip(".") or None, size_bytes=e.size_bytes)
        if self.dry_run:
            r.status, r.preview = S.CHECKED, (S.P_FAIL if e.failed else S.P_LEFT_OUT)
        else:
            r.status = S.FAILED if e.failed else S.LEFT_OUT
        return r

    @staticmethod
    def _zip_notes(zips: ZipExpansionResult) -> list[str]:
        """one line for the members that did not become a source (each has its own entry on the list)"""
        entries = [e for c in zips.containers if c.refusal is None for e in c.not_filed]
        if not entries:
            return []
        failed = sum(1 for e in entries if e.failed)
        return [f"aus ZIP-Archiven: {len(entries) - failed} Datei(en) bewusst ausgelassen, {failed} nicht "
                "aufgenommen (einzeln in 'papierkram dokumente nicht-aufgenommen')"]

    def transcriber_for(self, source: IntakeSource, request: TranscriptionRequest,
                        gate: Gate | None = None) -> Transcriber:
        """the transcriber of this source for exactly this request - the last gate before anything is
        sent: a source below inbox/dokumente/lokal/ or marked local gets the local one, or nothing at
        all (a file without a local text is stored by it without a transcript, NoTranscript); a source for
        the API passes the bank rule once more on what the request carries (its local text, the
        extracted text and tables of a locally read file - a locally read file without them is
        refused, BankRule -, local_unreadable: see FileInspection). gate: asked between the calls of a
        document in page ranges (RunBudget.gate)"""
        if request.path != source.path:
            raise IntakeError(f"{source.path.name}: interner Fehler - die Anfrage gilt einer anderen Datei "
                              f"({request.file_name}); nichts gesendet")
        if self.location.in_local_zone(source.path) and not source.local:
            raise IntakeError(f"{source.path.name}: liegt unter einem lokal/-Ordner des Eingangs und darf nicht an "
                              "die API - nichts gesendet")
        if not source.local:
            self.guard.check(source.path, request.local_text, source.original_name, request.local_unreadable,
                             extracted=request.extracted, container_name=source.container)
        transcriber = self.transcriber(source.local)
        if source.local and transcriber.source != "lokal":
            raise IntakeError(f"{source.path.name}: darf nicht an die API - kein lokaler Transkribierer, "
                              "nichts gesendet")
        return TranscriberStack.gated(transcriber, gate)

    @property
    def output_tokens_limit(self) -> int:
        """[dokumente] max_output_tokens: the most one API answer may hold (read when first needed)"""
        if self._output_tokens_limit is None:
            self._output_tokens_limit = TranscriberFactory.max_output_tokens(self.ctx)
        return self._output_tokens_limit

    def call_limit(self, header_only: bool) -> int:
        """the output tokens one call of a document may use: a header-only call its fixed limit
        (HeaderPrompt.MAX_TOKENS), a transcription output_tokens_limit - the number the paid-failure
        memory compares against"""
        return HeaderPrompt.MAX_TOKENS if header_only else self.output_tokens_limit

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
                r.preview = (S.P_LEFT_OUT if r.left_out else S.P_TOO_LONG if r.too_long
                             else S.P_PAID if r.paid_failure else S.P_FAIL)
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
                r.estimated_usd = cost = p.estimated(estimate)
                if stopped or spent + cost > self.budget:
                    stopped = True
                    r.status, r.wait_reason, r.preview = S.WAITING, S.WAIT_BUDGET, S.P_WAIT
                    continue
                spent += cost
                if key_problem:
                    r.reason, r.preview = key_problem, S.P_FAIL
        return [p.result for p in planned]

    # --- texts ---------------------------------------------------------------------------------------
    def shown_source(self, source: IntakeSource) -> str:
        """how the report names a source: its path, a ZIP member as '<archive as shown>!/<member path>'"""
        if source.container_path is not None:
            return f"{self.shown(source.container_path)}{IntakeSource.IN_ARCHIVE}{source.member_path}"
        return self.shown(source.path)

    def shown(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.ctx.data_dir.root).as_posix()
        except ValueError:
            return str(path)

    @classmethod
    def failure(cls, error: Exception, path: Path) -> str:
        """the per-file failure text (reason); an unexpected exception is logged with its traceback"""
        text = cls.reason(error, path)
        if isinstance(error, (UserError, OSError, sqlite3.Error)):
            log.warning("intake failed: %s", text)
        else:
            log.error("intake failed unexpectedly: %s", text, exc_info=error)
        return text

    @staticmethod
    def reason(error: BaseException, path: Path) -> str:
        """the German text of a per-file failure, starting with the file name; an unexpected
        exception keeps its type and message"""
        if isinstance(error, UserError):
            text = str(error)
        elif isinstance(error, OSError):
            text = f"Dateifehler ({error.strerror or type(error).__name__})"
        elif isinstance(error, sqlite3.Error):
            text = f"Dokumentenindex nicht geschrieben ({type(error).__name__}: {error})"
        else:
            text = (f"unerwarteter Fehler {type(error).__name__}: {error} - die Datei bleibt liegen; "
                    "Einzelheiten im Protokoll")
        return text if text.startswith(path.name) else f"{path.name}: {text}"
