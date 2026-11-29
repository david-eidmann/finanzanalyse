"""The second pass of the intake: transcription calls on up to `parallel` worker threads, everything
that writes on the main thread.

One writer: a worker thread only runs Transcriber.transcribe(request). Store, sidecars, index,
source release and database are touched by the main thread only, one file at a time and in the
planned order (IntakeStep.process); so the report keeps the planned order as well. Calls are
submitted in planned order ahead of the file being stored, at most `parallel` in flight. A
follower (twin with the same bytes, text-identical version) gets no call: the same sha256 is never
in flight twice.

Budget (RunBudget): before a call is submitted, measured + reserved(in flight) + estimate(next) must
stay within the limit. When it does not and calls are still in flight, the decision waits for them
(their measured cost replaces the reservation); when it still does not with nothing in flight, the
run stops sending: every remaining file that needs the API waits ("wartet (Budget)"); files that
need no call (duplicates, versions, local ones) are still done. So the stop falls on the same file
whatever `parallel` is.

Stops (IntakeReport.aborted): a refused key (401/403), MAX_API_ERRORS API call errors in a row (after
the retries of RetryingTranscriber: credit used up, outage) and Ctrl+C. Nothing more is sent; the
calls in flight are still collected and their files stored; every other remaining file is "nicht
versucht" and stays where it is. A second Ctrl+C while collecting ends at once."""
from __future__ import annotations

import logging
from collections import deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

from ..transcription.errors import ApiAuthenticationError, ApiCallError, TranscriptionError
from .intake_error import IntakeError
from .intake_progress import IntakeProgress
from .intake_step import IntakeStep
from .planned_source import PlannedSource
from .run_budget import RunBudget

log = logging.getLogger("finanzanalyse.documents.intake")


class IntakeScheduler:
    MAX_API_ERRORS = 5
    POLL_SECONDS = 0.5          # wait() wakes up this often, so Ctrl+C reaches the main thread

    def __init__(self, intake, step: IntakeStep, budget: RunBudget, parallel: int,
                 progress: IntakeProgress | None = None):
        self.intake = intake
        self.step = step
        self.budget = budget
        self.parallel = parallel
        self.progress = progress
        self.abort_reason: str | None = None
        self._queue: deque[PlannedSource] = deque()
        self._in_flight: dict[Future, PlannedSource] = {}
        self._api_errors = 0
        self._interrupted = False
        self._pool: ThreadPoolExecutor | None = None

    def run(self, planned: list[PlannedSource]) -> None:
        self._queue = deque(p for p in planned if p.needs_call)
        for p in self._queue:
            p.call_state = PlannedSource.QUEUED
        with ThreadPoolExecutor(max_workers=self.parallel, thread_name_prefix="intake") as pool:
            self._pool = pool
            try:
                for number, p in enumerate(planned, start=1):
                    self._top_up()
                    while p.call_state in (PlannedSource.QUEUED, PlannedSource.IN_FLIGHT):
                        self._collect()
                        self._top_up()
                    self._finish(p)
                    if self.progress is not None:
                        self.progress.file_done(number, p.result, self.budget.measured)
            finally:
                self._drain()

    # --- submitting ----------------------------------------------------------------------------------
    def _top_up(self) -> None:
        if self.abort_reason is not None:
            while self._queue:
                self._queue.popleft().call_state = PlannedSource.NOT_TRIED
            return
        while self._queue and len(self._in_flight) < self.parallel:
            p = self._queue[0]
            cost = self.budget.cost_of(p.charged_pages) if p.needs_api else None
            if cost is not None:
                if self.budget.stop_text is None and not self.budget.fits(cost):
                    if self._in_flight:
                        return          # decide when the calls in flight have their real cost
                    self.budget.stop(cost, p.name)
                if self.budget.stop_text is not None:
                    self._queue.popleft().call_state = PlannedSource.BUDGET
                    continue
            self._queue.popleft()
            try:
                request, transcriber = self.step.prepare(p)
            except Exception as e:      # noqa: BLE001 - the last gate refused, or the request cannot be built
                p.call_state, p.outcome_error = PlannedSource.REFUSED, e
                continue
            if cost is not None:
                p.estimate = cost
                self.budget.reserve(p.index, cost)
            p.call_state = PlannedSource.IN_FLIGHT
            self._in_flight[self._pool.submit(transcriber.transcribe, request)] = p

    # --- collecting ----------------------------------------------------------------------------------
    def _collect(self) -> None:
        if not self._in_flight:
            raise IntakeError("interner Fehler: es wird auf eine Datei gewartet, die nicht gesendet ist")
        try:
            done, _ = wait(list(self._in_flight), timeout=self.POLL_SECONDS, return_when=FIRST_COMPLETED)
        except KeyboardInterrupt:
            self._interrupt()
            return
        for future in sorted(done, key=lambda f: self._in_flight[f].index):
            self._take(future, self._in_flight.pop(future))

    def _take(self, future: Future, p: PlannedSource) -> None:
        try:
            p.outcome = future.result()
        except Exception as e:      # noqa: BLE001 - every error of the call is that file's failure
            p.outcome_error = e
        except BaseException as e:  # noqa: BLE001 - KeyboardInterrupt/SystemExit inside a worker
            p.outcome_error = IntakeError(f"{p.name}: Aufruf abgebrochen ({type(e).__name__})")
            self._interrupt()
        p.call_state = PlannedSource.DONE
        if p.needs_api:
            usage = None
            if p.outcome is not None and p.outcome.quelle == "api":
                usage = p.outcome.usage
            elif isinstance(p.outcome_error, TranscriptionError):
                usage = p.outcome_error.usage
            self.budget.settle(p.index, usage.cost() if usage is not None else None, p.charged_pages)
            self._judge(p)

    def _judge(self, p: PlannedSource) -> None:
        """the run stops on a refused key and after MAX_API_ERRORS API call errors in a row (any
        other answer of the API - a transcript, a refusal, a truncated answer - ends the row)"""
        error = p.outcome_error
        if isinstance(error, ApiAuthenticationError):
            self._abort(self.intake.reason(error, p.source.path))
            return
        if isinstance(error, ApiCallError):
            self._api_errors += 1
            if self._api_errors >= self.MAX_API_ERRORS:
                self._abort(f"{self._api_errors} API-Fehler hintereinander (zuletzt "
                            f"{self.intake.reason(error, p.source.path)}) - Guthaben aufgebraucht oder Störung "
                            "der API? Ein neuer Lauf macht weiter")
            return
        self._api_errors = 0

    def _interrupt(self) -> None:
        if self._interrupted:
            raise KeyboardInterrupt
        self._interrupted = True
        self._abort("Gunnar hat den Lauf mit Strg+C abgebrochen - die laufenden Aufrufe wurden noch abgelegt")

    def _abort(self, reason: str) -> None:
        if self.abort_reason is None:
            self.abort_reason = reason
            log.warning("intake stopped: %s", reason)

    def _drain(self) -> None:
        """on an unexpected exit: wait for the calls in flight (the pool joins its threads anyway)"""
        for future in list(self._in_flight):
            future.cancel()

    # --- storing -------------------------------------------------------------------------------------
    def _finish(self, p: PlannedSource) -> None:
        state = p.call_state
        if state == PlannedSource.BUDGET:
            self.step.wait_budget(p)
        elif self.abort_reason is not None and state != PlannedSource.DONE:
            self.step.skip(p)
        elif state == PlannedSource.REFUSED:
            self.step.fail(p, p.outcome_error)
        else:
            self.step.process(p)
