"""The second pass of the intake: transcription calls on up to `parallel` worker threads, everything
that writes on the main thread.

One writer: a worker thread only runs Transcriber.transcribe(request). Store, sidecars, index,
source release and database are touched by the main thread only, one file at a time and in the
planned order (IntakeStep.process); so the report keeps the planned order as well. Calls are
submitted in planned order ahead of the file being stored, at most `parallel` in flight. A
follower (twin with the same bytes, text-identical version) gets no call: the same sha256 is never
in flight twice.

Budget (RunBudget): before a document is submitted, measured + reserved(in flight) + estimate(next)
must stay within the limit - for a document in page ranges the estimate of ALL its calls, reserved
before its first call; between its calls the worker asks RunBudget.gate (a "no" stops that document
and the run's sending). When it does not and calls are still in flight, the decision waits for them
(their measured cost replaces the reservation); when it still does not with nothing in flight, the
run stops sending: every remaining file that needs the API waits ("wartet (Budget)"); files that
need no call (duplicates, versions, local ones) are still done. So the stop falls on the same file
whatever `parallel` is.

Stops (IntakeReport.aborted): a refused key (401/403), MAX_API_ERRORS API call errors in a row (after
the retries of RetryingTranscriber: credit used up, outage) and Ctrl+C. Nothing more is sent: the
abort signal (_aborted) is honoured by the gate of every document in page ranges as well ("run not
aborted AND budget allows"), so such a document stops after the call it is making (a call already
streaming is finished and paid, never cut) - nothing stored, a paid failure 'abbruch'
(RunAbortedStopError). The calls in flight are still collected and their files stored; every other
remaining file is "nicht versucht" and stays where it is.

A second Ctrl+C (or any other exception out of the loop) ends the run without losing money already
spent (_wind_down): the calls in flight cannot be cut (the pool waits for its threads anyway), so
they are awaited - a further Ctrl+C while waiting is ignored - and every paid call that came back
goes through the normal path (IntakeStep.process): stored, or remembered as a paid failure. The file
whose processing the exception cut is not touched again (no second half-processing).

A non-retryable 400 for a PDF the local reader could not open (request.local_unreadable) and for
which nothing was billed says something about that file, not about the run: it does not count
toward MAX_API_ERRORS, and the file fails as not readable (also the API could not read it)."""
from __future__ import annotations

import logging
import threading
from collections import deque
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

from ..transcription.errors import (ApiAuthenticationError, ApiCallError, TranscriptionError,
                                    TranscriptionStoppedError, UnreadableDocumentError)
from ..transcription.ranged_transcriber import Gate
from .intake_error import IntakeError
from .intake_progress import IntakeProgress
from .intake_step import IntakeStep
from .planned_source import PlannedSource
from .run_aborted_stop_error import RunAbortedStopError
from .run_budget import RunBudget

log = logging.getLogger("finanzanalyse.documents.intake")


class IntakeScheduler:
    MAX_API_ERRORS = 5
    POLL_SECONDS = 0.5          # wait() wakes up this often, so Ctrl+C reaches the main thread
    INTERRUPTED = ("Gunnar hat den Lauf mit Strg+C abgebrochen - nichts mehr gesendet; die laufenden Aufrufe "
                   "wurden noch abgelegt, ein Dokument in Seitenbereichen nach seinem laufenden Teil angehalten "
                   "(bezahlt und vermerkt)")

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
        self._winding_down = False
        self._aborted = threading.Event()               # set with abort_reason; read by the workers' gates
        self._stopped_by_abort: set[int] = set()        # documents a gate stopped for the abort (index)
        self._processing: PlannedSource | None = None   # the file in IntakeStep right now
        self._pool: ThreadPoolExecutor | None = None

    def run(self, planned: list[PlannedSource]) -> None:
        self._queue = deque(p for p in planned if p.needs_call)
        for p in self._queue:
            p.call_state = PlannedSource.QUEUED
        with ThreadPoolExecutor(max_workers=self.parallel, thread_name_prefix="intake") as pool:
            self._pool = pool
            finished = 0
            try:
                for number, p in enumerate(planned, start=1):
                    self._top_up()
                    while p.call_state in (PlannedSource.QUEUED, PlannedSource.IN_FLIGHT):
                        self._collect()
                        self._top_up()
                    self._processing = p
                    self._finish(p)
                    self._processing, finished = None, number
                    if self.progress is not None:
                        self.progress.file_done(number, p.result, self.budget.measured)
            except BaseException:
                self._wind_down(planned[finished:])
                raise

    # --- submitting ----------------------------------------------------------------------------------
    def _top_up(self) -> None:
        if self.abort_reason is not None:
            while self._queue:
                self._queue.popleft().call_state = PlannedSource.NOT_TRIED
            return
        while self._queue and len(self._in_flight) < self.parallel:
            p = self._queue[0]
            cost = self.budget.cost_of(p) if p.needs_api else None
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
                gate = self._gate(p) if p.needs_api else None
                request, transcriber = self.step.prepare(p, gate)
            except Exception as e:      # noqa: BLE001 - the last gate refused, or the request cannot be built
                p.call_state, p.outcome_error = PlannedSource.REFUSED, e
                continue
            if cost is not None:
                p.estimate = cost
                self.budget.reserve(p.index, cost)
            p.call_state = PlannedSource.IN_FLIGHT
            self._in_flight[self._pool.submit(transcriber.transcribe, request)] = p

    def _gate(self, p: PlannedSource) -> Gate:
        """asked by a document in page ranges before each call after its first (worker thread): the run
        is not aborted AND the budget allows it (RunBudget.gate). A stop for the abort is noted, so the
        document's failure says so (_take)."""
        budget_gate = self.budget.gate(p.index, p.name, p.charged_pages)
        aborted, stopped = self._aborted, self._stopped_by_abort

        def may_go_on(request, spent, remaining) -> bool:
            if aborted.is_set():
                stopped.add(p.index)
                return False
            return budget_gate(request, spent, remaining)
        return may_go_on

    # --- collecting ----------------------------------------------------------------------------------
    def _collect(self) -> None:
        if not self._in_flight:
            raise IntakeError("interner Fehler: es wird auf eine Datei gewartet, die nicht gesendet ist")
        try:
            done, _ = wait(list(self._in_flight), timeout=self.POLL_SECONDS, return_when=FIRST_COMPLETED)
        except KeyboardInterrupt:
            self._interrupt()
            return
        self._take_all(done)

    def _take_all(self, done) -> None:
        """each one leaves _in_flight only after it was taken: an interrupt in between leaves it for
        _wind_down"""
        for future in sorted(done, key=lambda f: self._in_flight[f].index):
            self._take(future, self._in_flight[future])
            del self._in_flight[future]

    def _take(self, future: Future, p: PlannedSource) -> None:
        try:
            p.outcome = future.result()
        except Exception as e:      # noqa: BLE001 - every error of the call is that file's failure
            p.outcome_error = e
        except BaseException as e:  # noqa: BLE001 - KeyboardInterrupt/SystemExit inside a worker
            p.outcome_error = IntakeError(f"{p.name}: Aufruf abgebrochen ({type(e).__name__})")
            self._interrupt()
        if isinstance(p.outcome_error, TranscriptionStoppedError) and p.index in self._stopped_by_abort:
            p.outcome_error = RunAbortedStopError.of(p.name, p.calls, p.outcome_error.usage)
        p.call_state = PlannedSource.DONE
        if p.needs_api:
            usage = None
            if p.outcome is not None and p.outcome.quelle == "api":
                usage = p.outcome.usage
            elif isinstance(p.outcome_error, TranscriptionError):
                usage = p.outcome_error.usage
            self.budget.settle(p.index, usage.cost() if usage is not None else None, p.charged_pages,
                               calls=usage.calls if usage is not None else 1, planned_calls=p.calls,
                               per_page=not p.header_only)
            if self._unreadable_for_api(p, usage):
                return
            self._judge(p)

    def _unreadable_for_api(self, p: PlannedSource, usage) -> bool:
        """a 400 (not retryable, nothing billed) for a PDF the local reader could not open: the file's
        failure 'nicht lesbar', not counted toward the API errors in a row"""
        error = p.outcome_error
        if (usage is not None or not isinstance(error, ApiCallError) or isinstance(error, ApiAuthenticationError)
                or error.retryable or error.status != 400 or not p.inspection.locally_unreadable):
            return False
        p.outcome_error = UnreadableDocumentError(
            f"{p.name}: PDF lässt sich lokal nicht lesen, und auch die API konnte es nicht lesen ({error}) - nichts "
            "berechnet, die Datei bleibt liegen")
        return True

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
            if self._winding_down:
                return
            raise KeyboardInterrupt
        self._interrupted = True
        self._abort(self.INTERRUPTED)

    def _abort(self, reason: str) -> None:
        self._aborted.set()
        if self.abort_reason is None:
            self.abort_reason = reason
            log.warning("intake stopped: %s", reason)

    def _wind_down(self, unfinished: list[PlannedSource]) -> None:
        """an exit by an exception (a second Ctrl+C, an unexpected error): nothing more is sent, the
        calls in flight are awaited, and every paid call that came back is stored or remembered as a
        paid failure through IntakeStep.process - except the file whose processing the exception cut"""
        self._winding_down = True
        self._aborted.set()
        for future in list(self._in_flight):
            if future.cancel():         # never started: nothing sent, nothing paid
                self._in_flight.pop(future).call_state = PlannedSource.NOT_TRIED
        while self._in_flight:
            try:
                done, _ = wait(list(self._in_flight), timeout=self.POLL_SECONDS, return_when=FIRST_COMPLETED)
                self._take_all(done)
            except KeyboardInterrupt:
                log.warning("intake: waiting for %d call(s) in flight - paid, they get stored or remembered",
                            len(self._in_flight))
        came_back = [p for p in unfinished
                     if p is not self._processing and p.call_state == PlannedSource.DONE and p.needs_api]
        for p in came_back:
            self.step.process(p)
        if came_back:
            log.warning("intake interrupted: %d API call(s) that came back still processed: %s", len(came_back),
                        ", ".join(f"{p.name} ({p.result.status})" for p in came_back))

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
