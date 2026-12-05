"""'papierkram scan lauf': collect the feeds (FeedCollector), then the stages in order - each an object with
`name` and `run(report)`, built as Stage(run_context) from STAGES ('module:Class', imported when the run
starts). A stage whose module does not exist yet is NOT BUILT: the run does the stages before the first
missing one and says plainly which ones it did not do (never a silent success). --bis cuts the list after
'lesen' (seiten) or 'kopf' (gruppen). A further stage is one more line in STAGES - nothing else changes.

A real run holds the archive's run lock (ArchiveRunLock) from before the collection to the end. Ctrl+C and a
stage's ScanError stop the run cleanly: everything paid so far is in the page cache (stages store each answer
the moment it arrives), the report says why it stopped (exit code 1); a budget stop in any stage is a normal end
(named with its stage): the paid stages after it wait for the next run (it continues from the cache), the free
ones (FREE: ablegen, bereich, pruefseite) still run so that what was paid is filed and shown.
--dry-run: ScanPreview instead of the stages - nothing copied, nothing written, nothing sent.

Batch (ScanBatch, rc.batch): a real run (not --lokal) first asks the open batches and fetches what ended into the
inbox (an API error there is a note: the requests keep waiting); the paid stages book fetched answers through
their gates. A paid stage that reports 'wartet auf Batch' sets report.stopped without failing - the paid stages
after it are left out as after a budget stop; of the free ones only FREE_WHILE_WAITING (pruefseite) runs while
requests wait in an open batch - filing early would change the marks of the grouping's windows and make the
next round pay the grouping of the same pile again; 'ablegen' and 'bereich' wait for the round in which nothing
is open (a budget stop without an open batch still runs every free stage). --warten: while something is in a batch and
nothing failed, rc.batch.wait() polls until a batch is fetched, then the stages after the collection run again
as freshly built objects (the stop of the round forgotten, stages_done without doubles, the stage reports of the
round kept in report.rounds - K4); Ctrl+C while waiting is a clean stop (failed),
everything stays in the batch book. A broken book or inbox file (BatchError) stops the run (failed). The run
report gets the section 'batch' (stage_reports) when the run used a batch."""
from __future__ import annotations

import importlib
import logging

from ..batch.batch_error import BatchError
from ..intake.archive_run_lock import ArchiveRunLock
from ..transcription.errors import TranscriptionError
from .feed_collector import FeedCollector
from .scan_error import ScanError
from .scan_feed_recognition import ScanFeedRecognition
from .scan_report import ScanReport
from .scan_run_context import ScanRunContext

log = logging.getLogger("papierkram.documents.scan")


class ScanRun:
    PACKAGE = "papierkram.documents.scan"
    _P = PACKAGE + "."
    STAGES: tuple[tuple[str, str], ...] = (
        ("aufnehmen", _P + "ingest_stage:IngestStage"),
        ("lesen", _P + "reading_stage:ReadingStage"),               # pruefen + lesen + klaeren (+ drittlesen with --gruendlich)
        ("ordnen", _P + "grouping.grouping_stage:GroupingStage"),
        ("kopf", _P + "filing.header_stage:HeaderStage"),
        ("ablegen", _P + "filing.filing_stage:FilingStage"),
        ("bereich", _P + "filing.chunk_stage:ChunkStage"),
        ("pruefseite", _P + "review.review_stage:ReviewStage"),
    )
    LAST = {"seiten": "lesen", "gruppen": "kopf"}
    # after a budget stop (not a failure) only the stages without API calls still run: what was paid is filed,
    # labelled and shown; the paid stages wait for the next run
    FREE = ("ablegen", "bereich", "pruefseite")
    # while requests wait in an open batch only these free stages run (see the module docstring)
    FREE_WHILE_WAITING = ("pruefseite",)
    # --warten: after a batch was fetched the stages run again, all but these
    BEFORE_WAIT = ("aufnehmen",)

    def __init__(self, run_context: ScanRunContext, collector: FeedCollector | None = None,
                 stages: list | None = None):
        """stages: ready stage objects instead of STAGES (tests)"""
        self.rc = run_context
        self.collector = collector or FeedCollector(run_context.ctx, ScanFeedRecognition(run_context.settings),
                                                    local=run_context.options.local)
        self._stages = stages

    def planned(self) -> list[tuple[str, str]]:
        until = self.LAST.get(self.rc.options.until) if self.rc.options.until else None
        result = []
        for name, target in self.STAGES:
            result.append((name, target))
            if name == until:
                break
        return result

    def build(self) -> tuple[list, list[str]]:
        """(the stage objects to run, the names of the planned stages not built yet)"""
        if self._stages is not None:
            return list(self._stages), []
        stages, missing = [], []
        for name, target in self.planned():
            if missing:
                missing.append(name)
                continue
            module_name, _, class_name = target.partition(":")
            try:
                module = importlib.import_module(module_name)
            except ModuleNotFoundError as e:
                if e.name and (e.name.startswith(self.PACKAGE + ".") or module_name.startswith(e.name + ".")):
                    log.info("stage %s not built yet (%s missing)", name, e.name)
                    missing.append(name)
                    continue
                raise
            cls = getattr(module, class_name, None)
            if cls is None:
                missing.append(name)
                continue
            stages.append(cls(self.rc))
        return stages, missing

    def run(self) -> ScanReport:
        report = ScanReport(self.rc.store, self.rc.options.dry_run, self.rc.settings.separator_side)
        if self.rc.options.dry_run:
            from .scan_preview import ScanPreview
            self._collect(report)
            report.not_built = self.build()[1]
            ScanPreview(self.rc).fill(report)
            return report
        with ArchiveRunLock(self.rc.ctx.data_dir):
            self._collect(report)
            stages, report.not_built = self.build()
            try:
                self._refresh(report)
                self._run_stages(stages, report)
                while self._should_wait(report):
                    if not self._wait(report):
                        break
                    self._again(report)
                    stages = self.build()[0]        # fresh stage objects: none carries the last round's state
                    self._run_stages([s for s in stages if s.name not in self.BEFORE_WAIT], report)
            except BatchError as e:       # the book or an inbox file is broken: nothing more is sent
                report.stopped = f"Batch: {e}"
                report.failed = True
            if self.rc.batch.lines():
                report.stage_reports["batch"] = self.rc.batch
        return report

    def _run_stages(self, stages: list, report: ScanReport) -> None:
        for stage in stages:
            if report.stopped and stage.name not in self._free(report):
                report.skipped.append(stage.name)
                continue
            try:
                stage.run(report)
            except KeyboardInterrupt:
                report.stopped = (f"von Hand abgebrochen (Strg+C) im Schritt '{stage.name}' - alles Bezahlte "
                                  "ist im Seiten-Cache, ein neuer Lauf macht dort weiter")
                report.failed = True
                report.stopped_in = stage.name
                break
            except (ScanError, BatchError) as e:
                report.stopped = f"Schritt '{stage.name}': {e}"
                report.failed = True
                report.stopped_in = stage.name
                break
            if stage.name not in report.stages_done:
                report.stages_done.append(stage.name)
            if report.stopped and report.stopped_in is None:
                report.stopped_in = stage.name
                report.stopped = f"im Schritt '{stage.name}': {report.stopped}"
                if report.failed:
                    break

    def _free(self, report: ScanReport) -> tuple[str, ...]:
        """the stages that still run after a stop: all free ones, only FREE_WHILE_WAITING while a batch is open"""
        if not report.failed and self.rc.batch.waiting():
            return self.FREE_WHILE_WAITING
        return self.FREE

    def _refresh(self, report: ScanReport) -> None:
        """the open batches asked, the ended ones fetched into the inbox (not with --lokal: nothing to the API)"""
        if self.rc.options.local:
            return
        try:
            self.rc.batch.refresh()
        except TranscriptionError as e:
            report.notes.append(f"Batch-Stand nicht abgefragt ({e}) - die Anfragen darin warten weiter und werden "
                                "nicht noch einmal gesendet")

    def _should_wait(self, report: ScanReport) -> bool:
        """--warten: something is still in a batch and nothing failed"""
        return bool(self.rc.options.wait and not report.failed and not self.rc.options.local
                    and self.rc.batch.waiting())

    def _wait(self, report: ScanReport) -> bool:
        """polls until a batch was fetched (True); False: nothing open any more, or the wait broke off"""
        try:
            return self.rc.batch.wait()
        except KeyboardInterrupt:
            report.stopped = ("von Hand abgebrochen (Strg+C) beim Warten auf den Batch - alles steht im Batch-Buch, "
                              f"'{self.rc.batch.command}' holt später ab und macht weiter")
        except TranscriptionError as e:
            report.stopped = (f"Warten auf den Batch gescheitert ({e}) - alles steht im Batch-Buch, "
                              f"'{self.rc.batch.command}' holt später ab und macht weiter")
        report.failed = True
        report.stopped_in = None
        return False

    @staticmethod
    def _again(report: ScanReport) -> None:
        """a fetched batch: the stop of the last round is forgotten, the stages after the collection run again"""
        report.stopped = None
        report.stopped_in = None
        report.skipped = []
        if report.stage_reports:
            report.rounds.append(report.stage_reports)
            report.stage_reports = {}

    def _collect(self, report: ScanReport) -> None:
        self.rc.sources = self.collector.collect(list(self.rc.options.paths))
        report.sources = list(self.rc.sources)
        report.not_feeds = list(self.collector.not_feeds)
        report.other_files = self.collector.other_files
        report.notes += self.collector.notes
