"""Stage 'lesen' of 'scan lauf': the paid per-page work over the page cache - the cheap check ('pruefen'), the
reading ('lesen'), the second reading of doubtful pages ('klaeren') and with --gruendlich the tie-break of
disputed numbers ('drittlesen') - done by AI's ReadingRun, which stores every
answer in the page record the moment it arrives and writes the ledger. Blocked feeds are never sent (ReadingRun
skips every page that occurs only in blocked feeds). Its report goes into the run report under 'lesen'; a stop
(budget, API key refused, repeated API errors) is copied into report.stopped - a budget stop is no failure.

Budget: what the run may still spend (ScanRunContext.budget_left: the budget minus what this run paid directly
minus what it submitted to batches). Batch (ScanBatch): the stage's gate goes in front of the reader's
transcriber (ReadingRun takes fetched answers - their ledger lines were written when they were fetched -, queues
with --batch, never sends what waits in a batch, confirms every stored answer with done). As soon as the queued
requests fill a batch part (ScanBatch.full) ReadingRun starts no further call and, once the calls in flight are
stored, submits them during the run (early_submit, on the main thread), so a big backlog never holds every image
in memory; the rest is submitted after a normal end (a broken-off round
submits nothing more, the next run queues it again). At the end - also on Ctrl+C or an error - the confirmed inbox
files are flushed; after a run without a stop the fetched answers of the stage nobody needed are settled (paid,
booked, removed). Pages waiting for a batch stop the run like a budget stop (report.stopped = the wait text, no
failure). A submit that fails or is unclear is a ScanError (the book keeps an unclear submit, the next run
resolves it)."""
from __future__ import annotations

import logging
from decimal import Decimal

from ..batch.batch_error import BatchError
from ..transcription.errors import TranscriptionError
from .ai.reading_run import ReadingRun
from .scan_error import ScanError
from .scan_report import ScanReport
from .scan_run_context import ScanRunContext

log = logging.getLogger("papierkram.documents.scan")


class ReadingStage:
    name = "lesen"

    def __init__(self, run: ScanRunContext):
        self.rc = run

    def run(self, report: ScanReport) -> None:
        o = self.rc.options
        if o.local:
            report.notes.append("--lokal: keine Seite an die API gesendet")
            return
        gate = self.rc.batch.gate(self.name)
        budget = max(Decimal(0), self.rc.budget_left(report))
        submits = gate is not None and gate.submit
        try:
            run = ReadingRun(self.rc.ctx, self.rc.store, self.rc.settings, budget, o.parallel, o.thorough,
                             self.rc.progress, gate=gate, batch_full=self._full if submits else None,
                             early_submit=self._submit if submits else None)
            reading = run.run()
            report.stage_reports[self.name] = reading
            if gate is not None:
                self._submit(run.unsubmitted_usd)
        finally:
            if gate is not None:
                self.rc.batch.flush()
        stop = getattr(reading, "stopped", None)
        if stop:
            report.stopped = stop
            report.failed = bool(getattr(reading, "failed", False))
        elif getattr(reading, "resting", 0):
            report.stopped = self.rc.batch.wait_text(self.name)
        if gate is not None and not stop:
            self.rc.batch.settle(self.name, run.policy.stages)

    def _full(self) -> bool:
        return self.rc.batch.full

    def _submit(self, estimate: Decimal) -> None:
        try:
            self.rc.batch.submit(self.name, estimate)
        except (BatchError, TranscriptionError) as e:
            raise ScanError(f"Batch einreichen: {e}") from None
