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
--dry-run: ScanPreview instead of the stages - nothing copied, nothing written, nothing sent."""
from __future__ import annotations

import importlib
import logging

from ..intake.archive_run_lock import ArchiveRunLock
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
            for stage in stages:
                if report.stopped and stage.name not in self.FREE:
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
                except ScanError as e:
                    report.stopped = f"Schritt '{stage.name}': {e}"
                    report.failed = True
                    report.stopped_in = stage.name
                    break
                report.stages_done.append(stage.name)
                if report.stopped and report.stopped_in is None:
                    report.stopped_in = stage.name
                    report.stopped = f"im Schritt '{stage.name}': {report.stopped}"
                    if report.failed:
                        break
        return report

    def _collect(self, report: ScanReport) -> None:
        self.rc.sources = self.collector.collect(list(self.rc.options.paths))
        report.sources = list(self.rc.sources)
        report.not_feeds = list(self.collector.not_feeds)
        report.other_files = self.collector.other_files
        report.notes += self.collector.notes
