"""Stage 'lesen' of 'scan lauf': the paid per-page work over the page cache - the cheap check ('pruefen'), the
reading ('lesen'), the second reading of doubtful pages ('klaeren') and with --gruendlich the tie-break of
disputed numbers ('drittlesen') - done by AI's ReadingRun, which stores every
answer in the page record the moment it arrives and writes the ledger. Blocked feeds are never sent (ReadingRun
skips every page that occurs only in blocked feeds). Its report goes into the run report under 'lesen'; a stop
(budget, API key refused, repeated API errors) is copied into report.stopped - a budget stop is no failure."""
from __future__ import annotations

import logging

from .ai.reading_run import ReadingRun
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
        reading = ReadingRun(self.rc.ctx, self.rc.store, self.rc.settings, o.budget, o.parallel, o.thorough,
                             self.rc.progress).run()
        report.stage_reports[self.name] = reading
        stop = getattr(reading, "stopped", None)
        if stop:
            report.stopped = stop
            report.failed = bool(getattr(reading, "failed", False))
