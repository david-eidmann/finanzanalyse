"""The paid per-page work of 'scan lauf' over the page cache: cheap check, reading, second reading and with
thorough the tie-break of disputed numbers (ReadingPolicy says which page needs what), resumable and budgeted.

Threads: the API calls run on `parallel` worker threads; everything else runs on the calling (main) thread:
rendering the page image (pypdfium2), storing each answer in the page record and the ledger THE MOMENT it
arrives, the budget decisions. A page needing several steps (check, then reading, then second reading) gets
them in successive rounds of the same run.

Effort: the reader at READ_EFFORT, with thorough at THOROUGH_READ_EFFORT; the verification reading (VerifyPrompt,
the clarifying model - Opus again, framed as a careful proofreading) at CLARIFY_EFFORT; the tie-break
(TieBreaker, the clarifying model) at TieBreakPrompt.EFFORT ('max').
Image: PageRenderer.jpeg at settings.edge (the check at CheckPrompt.EDGE), turned upright by the local rotation
when it is sure or comes from the format (separator slips: 270), else as scanned; the verification gets the page
as the reader found it upright; the tie-break gets it upright (rotation of the reading of record) in
TieBreakPrompt.BANDS rendered at TieBreakPrompt.BAND_EDGE, with the disputed places (NumberDisputes)
computed here on the main thread.
Progress: one line per stored answer, '[n/N] gelesen 12.3 inhalt 0,06 USD (Summe 1,23 USD)' (N = calls planned
so far; a later round adds the verification readings).

Budget (RunBudget, the intake's semantics): before a call is sent, its estimate (ReadingEstimate.per_call:
pilot constants, the observed mean once 3 calls of that stage and model are measured) must fit next to the
measured cost and the reservations of the calls in flight; else the run stops sending - calls in flight are
still stored. A 401/403 stops at once, MAX_ERRORS_IN_A_ROW API errors in a row (after the retries of
ScanCallRetry) too. A paid but unusable answer is remembered in the page record (PageFailure) and the ledger;
after PageFailure.MAX_PER_STAGE of them the stage is not sent again for that prompt version.
Ctrl+C: answers that arrived are stored, calls not yet sent are cancelled, KeyboardInterrupt propagates.
The client is created only when there is something to send (ScanClientFactory.create - the test seam)."""
from __future__ import annotations

import itertools
import logging
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable

from ...intake.run_budget import RunBudget
from ...transcription.errors import ApiAuthenticationError, ApiCallError, TranscriptionError
from ...transcription.model_catalog import ModelCatalog
from .check_prompt import CheckPrompt
from .page_checker import PageChecker
from .page_failure import PageFailure
from .page_prompt import PagePrompt
from .page_reader import PageReader
from .page_verdict import PageVerdict
from .reading_comparison import ReadingComparison
from .verify_prompt import VerifyPrompt
from .reading_estimate import ReadingEstimate
from .reading_policy import ReadingPolicy
from .reading_report import ReadingReport
from .scan_client_factory import ScanClientFactory
from .tie_break_prompt import TieBreakPrompt
from .tie_break_settlement import TieBreakSettlement
from .tie_breaker import TieBreaker
from .usage_record import UsageRecord

log = logging.getLogger("papierkram.documents.scan")


@dataclass(frozen=True)
class _Job:
    page_hash: str
    ref: str
    feed_sha: str
    page_no: int
    stage: str
    model: str
    rotation: int
    edge: int
    hint: str
    disputes: tuple = ()        # the tie-break: NumberDispute per disputed place
    basis: str = ""             # the tie-break: TieBreakPrompt.basis of the two transcripts


class ReadingRun:
    MAX_ERRORS_IN_A_ROW = 3
    MAX_ROUNDS = 4
    READ_EFFORT = PageReader.DEFAULT_EFFORT     # normal day (measured: low/medium/high differ little on opus)
    THOROUGH_READ_EFFORT = "high"               # --gruendlich: quality first
    CLARIFY_EFFORT = "xhigh"

    def __init__(self, ctx, store, settings, budget: Decimal | None = None, parallel: int = 4,
                 thorough: bool = False, progress: Callable[[str], None] | None = None, *, model: str | None = None,
                 reread: bool = False, client=None, renderer_factory=None,
                 read_effort: str | None = None, clarify_effort: str = CLARIFY_EFFORT):
        self.ctx = ctx
        self.store = store
        self.settings = settings
        self.parallel = max(1, int(parallel))
        self.thorough = thorough
        self.progress = progress or (lambda text: None)
        self.read_model = ModelCatalog.check_priced(model or settings.read_model, "--modell / [scan] lese_modell")
        self.check_model = ModelCatalog.check_priced(settings.check_model, "[scan] pruef_modell")
        self.clarify_model = ModelCatalog.check_priced(settings.clarify_model, "[scan] klaer_modell")
        self.policy = ReadingPolicy(self.read_model, self.clarify_model, thorough, reread)
        self.estimate = ReadingEstimate(settings, thorough, self.read_model)
        self.budget = RunBudget(Decimal(budget) if budget is not None else RunBudget.DEFAULT_USD, self.estimate)
        self._client = client
        self._renderer_factory = renderer_factory
        self.read_effort = read_effort or (self.THOROUGH_READ_EFFORT if thorough else self.READ_EFFORT)
        self.clarify_effort = clarify_effort
        self.report = ReadingReport()
        self._stop = False
        self._errors_in_a_row = 0
        self._keys = itertools.count(1)
        self._planned = 0
        self._done = 0

    # --- run -----------------------------------------------------------------------------------------
    def run(self) -> ReadingReport:
        started = time.monotonic()
        order = self._pages()
        for page_hash, (ref, blocked) in order.items():
            record = self.store.page(page_hash)
            if blocked:
                self.report.counts["gesperrt"] += 1
            elif record.local.kind == "leer_sicher":
                self.report.counts["leer_sicher"] += 1
            elif self.policy.next_step(record, False) is None:
                self.report.counts["fertig"] += 1
        renderer = None
        try:
            for _ in range(self.MAX_ROUNDS):
                jobs = [job for job in (self._job(h, ref, blocked) for h, (ref, blocked) in order.items()) if job]
                if not jobs or self._stop:
                    break
                self._planned += len(jobs)
                if renderer is None:
                    renderer = self._renderer()
                self._execute(jobs, renderer)
        finally:
            if renderer is not None and hasattr(renderer, "close"):
                renderer.close()
            self._final_counts(order)
            self.report.seconds = time.monotonic() - started
        return self.report

    def _pages(self) -> dict[str, tuple[str, bool]]:
        """page hash -> (ref of its first place, blocked: it occurs in a blocked feed) in scan order"""
        pages: dict[str, tuple[str, bool]] = {}
        for place in self.store.places():
            if place.record.hash in pages:
                continue
            blocked = any((self.store.feed_by_sha(sha) is None or self.store.feed_by_sha(sha).blocked)
                          for sha, _ in place.record.occurrences)
            pages[place.record.hash] = (place.ref, blocked)
        return pages

    def _job(self, page_hash: str, ref: str, blocked: bool) -> _Job | None:
        record = self.store.page(page_hash)
        stage = self.policy.next_step(record, blocked)
        if stage is None:
            return None
        feed_sha, page_no = next((s, n) for s, n in record.occurrences if not self.store.feed_by_sha(s).blocked)
        local = record.local
        sure = local.rotation_sure or local.rotation_source == "format"
        upright = local.rotation if sure and local.rotation is not None else 0
        if stage == "pruefen":
            return _Job(page_hash, ref, feed_sha, page_no, stage, self.check_model, upright, CheckPrompt.EDGE, "")
        if stage == "lesen":
            return _Job(page_hash, ref, feed_sha, page_no, stage, self.read_model, upright, self.settings.edge,
                        self._hint(record))
        if stage == "drittlesen":
            first, second = PageVerdict.reader(record), PageVerdict.verification(record)
            return _Job(page_hash, ref, feed_sha, page_no, stage, self.clarify_model,
                        PageVerdict.rotation(record), TieBreakPrompt.BAND_EDGE, "",
                        tuple(PageVerdict.disputes(record)), TieBreakPrompt.basis(first.text, second.text))
        reading = PageVerdict.reader(record)
        return _Job(page_hash, ref, feed_sha, page_no, stage, self.clarify_model, reading.rotation,
                    self.settings.edge, self._hint(record))

    @staticmethod
    def _hint(record) -> str:
        local = record.local
        if local.kind == "trenner":
            return ("schmaler farbiger Zettel - vermutlich ein Trennzettel" if local.written
                    else "schmaler farbiger Zettel, vermutlich die unbeschriftete Rückseite eines Trennzettels")
        if local.kind in ("leer_unsicher", "sichtschutz"):
            text = "die Seite ist fast leer - vermutlich eine Rückseite"
            if local.kind == "sichtschutz":
                text += " mit Sichtschutzmuster"
            if record.check is not None:
                text += f"; eine erste Prüfung sagt '{record.check.art}': {record.check.grund}"
            return text
        return ""

    # --- calls ---------------------------------------------------------------------------------------
    def _execute(self, jobs: list[_Job], renderer) -> None:
        client = self._client_now()
        workers = {"pruefen": PageChecker(client, self.check_model),
                   "lesen": PageReader(client, self.read_model, self.settings.edge, self.read_effort),
                   "klaeren": PageReader(client, self.clarify_model, self.settings.edge, self.clarify_effort,
                                         role="klaeren", prompt=VerifyPrompt()),
                   "drittlesen": TieBreaker(client, self.clarify_model)}
        pending = deque(jobs)
        inflight = {}
        pool = ThreadPoolExecutor(self.parallel, thread_name_prefix="scan-lesen")
        try:
            while pending or inflight:
                while pending and len(inflight) < self.parallel and not self._stop:
                    job = pending.popleft()
                    cost = self.estimate.per_call(job.stage, job.model, empty=self.policy.probably_empty(
                        self.store.page(job.page_hash).local))
                    if not self.budget.fits(cost):
                        self.budget.stop(cost, f"Seite {job.ref}")
                        self._halt(self.budget.stop_text, failed=False)
                        break
                    key = next(self._keys)
                    self.budget.reserve(key, cost)
                    raw = self.store.raw_path(self.store.feed_by_sha(job.feed_sha))
                    if job.stage == "drittlesen":
                        image = tuple(renderer.jpeg_band(raw, job.page_no, job.edge, job.rotation, top, bottom)
                                      for top, bottom in TieBreakPrompt.BANDS)
                    else:
                        image = renderer.jpeg(raw, job.page_no, job.edge, job.rotation)
                    inflight[pool.submit(self._call, workers[job.stage], job, image)] = (job, key)
                if not inflight:
                    break
                done, _ = wait(list(inflight), return_when=FIRST_COMPLETED)
                for future in done:
                    job, key = inflight.pop(future)
                    self._store(job, key, future)
        except KeyboardInterrupt:
            for future, (job, key) in list(inflight.items()):
                if future.done() and not future.cancelled():
                    self._store(job, key, future)
            pool.shutdown(wait=False, cancel_futures=True)
            self._halt("abgebrochen (Strg+C)", failed=True)
            raise
        pool.shutdown(wait=True)

    @staticmethod
    def _call(worker, job: _Job, image: bytes):
        if job.stage == "pruefen":
            return worker.check(image, name=f"Seite {job.ref}")
        if job.stage == "drittlesen":
            return worker.decide(image, job.disputes, job.basis, job.rotation, name=f"Seite {job.ref}")
        return worker.read(image, job.rotation, job.hint, name=f"Seite {job.ref}")

    def _store(self, job: _Job, key: int, future) -> None:
        """main thread: the answer (or the paid failure) into the page record and the ledger at once"""
        error = future.exception()
        record = self.store.page(job.page_hash)
        if error is None:
            result = future.result()
            self._errors_in_a_row = 0
            if job.stage == "pruefen":
                record = record.with_check(result)
                self.report.counts["geprueft_leer" if result.empty else "geprueft_inhalt"] += 1
            elif job.stage == "drittlesen":
                record = record.with_tie_break(result)
                self.report.counts["drittgelesen"] += 1
                first, second = PageVerdict.reader(record), PageVerdict.verification(record)
                settlement = TieBreakSettlement(first.text, second.text, result)
                self.report.tie_breaks.append((job.ref, "; ".join(settlement.open_flags())
                                               or PageVerdict.note(record)))
            else:
                record = record.with_reading(result)
                self.report.counts["gelesen" if job.stage == "lesen" else "geklaert"] += 1
                if job.stage == "klaeren":
                    first = PageVerdict.reader(record)
                    for flag in ReadingComparison(first, result).flags() if first is not None else []:
                        self.report.flags.append((job.ref, flag))
            self.store.save_page(record)
            self._paid(job, key, result.usage, result.usd)
            self._tell(self.DONE_WORDS[job.stage], job, result.art, result.usd)
            return
        if not isinstance(error, TranscriptionError):
            self.budget.settle(key, None, 1, called=False)
            raise error
        if isinstance(error, ApiAuthenticationError):
            self.budget.settle(key, None, 1, called=False)
            self.report.failures.append((job.ref, job.stage, str(error)))
            self._halt(str(error), failed=True)
            return
        if error.usage is not None:         # a paid call whose answer is unusable
            usage = UsageRecord.to_dict(error.usage)
            usd = UsageRecord.usd(error.usage)
            version = {"pruefen": CheckPrompt.VERSION, "lesen": PagePrompt.VERSION,
                       "klaeren": VerifyPrompt.VERSION, "drittlesen": TieBreakPrompt.VERSION}[job.stage]
            failure = PageFailure(job.stage, error.usage.model, version, str(error), usage, usd,
                                  time.strftime("%Y-%m-%dT%H:%M:%S"))
            self.store.save_page(record.with_failure(failure))
            self._paid(job, key, usage, usd)
            self.report.counts["bezahlt_gescheitert"] += 1
            self.report.failures.append((job.ref, job.stage, str(error)))
            self._tell("unbrauchbar", job, job.stage, usd)
            return
        self.budget.settle(key, None, 1, called=False)
        self._tell("API-Fehler", job, job.stage, "")
        self.report.counts["api_fehler"] += 1
        self.report.failures.append((job.ref, job.stage, str(error)))
        if isinstance(error, ApiCallError):
            self._errors_in_a_row += 1
            if self._errors_in_a_row >= self.MAX_ERRORS_IN_A_ROW:
                self._halt(f"{self._errors_in_a_row} API-Fehler in Folge, zuletzt: {error}", failed=True)

    DONE_WORDS = {"pruefen": "geprüft", "lesen": "gelesen", "klaeren": "prüfgelesen", "drittlesen": "drittgelesen"}

    def _tell(self, what: str, job: _Job, detail: str, usd: str) -> None:
        """'[n/N] gelesen 12.3 inhalt 0,06 USD (Summe 1,23 USD)'"""
        self._done += 1
        money = (lambda d: f"{d:.2f}".replace(".", ","))
        cost = f" {money(Decimal(usd))} USD" if usd else ""
        self.progress(f"[{self._done}/{max(self._planned, self._done)}] {what} {job.ref} {detail}{cost} "
                      f"(Summe {money(self.report.usd)} USD)")

    def _paid(self, job: _Job, key: int, usage: dict, usd: str) -> None:
        self.store.ledger.append(job.stage, usage.get("model", job.model), key=job.page_hash, usd=usd or None,
                                 usage=usage)
        cost = Decimal(usd) if usd else None
        self.budget.settle(key, cost, 1, per_page=False)
        self.report.add_usd(usd)
        if cost is not None:
            self.estimate.observe(job.stage, job.model, cost)

    def _halt(self, text: str | None, failed: bool) -> None:
        self._stop = True
        if self.report.stopped is None:
            self.report.stopped = text
            self.report.failed = failed

    def _final_counts(self, order: dict[str, tuple[str, bool]]) -> None:
        for page_hash, (_, blocked) in order.items():
            if blocked:
                continue
            record = self.store.page(page_hash)
            if self.policy.next_step(record, False) is not None:
                self.report.counts["offen"] += 1
            elif record.failures and not record.readings and not (record.check is not None and record.check.empty):
                self.report.counts["aufgegeben"] += 1

    # --- seams ---------------------------------------------------------------------------------------
    def _client_now(self):
        if self._client is None:
            self._client = ScanClientFactory.create(self.ctx)
        return self._client

    def _renderer(self):
        if self._renderer_factory is not None:
            return self._renderer_factory()
        from ..local.page_renderer import PageRenderer
        return PageRenderer()
