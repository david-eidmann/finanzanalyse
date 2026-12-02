"""Stage 'aufnehmen' (no API): every collected feed into the cache (ScanStore.ingest: copy, re-hash, local
pre-work, page records, feed record last), then a feed of the quick inbox leaves it (FeedRelease) - its
duplicates (same bytes) too. A feed whose release fails stays in the inbox, named; the run goes on."""
from __future__ import annotations

import logging

from ..intake.source_location import SourceLocation
from .feed_release import FeedRelease
from .scan_error import ScanError
from .scan_report import ScanReport
from .scan_run_context import ScanRunContext

log = logging.getLogger("papierkram.documents.scan")


class IngestStage:
    name = "aufnehmen"

    def __init__(self, run: ScanRunContext, analyser=None, hasher=None):
        self.run_context = run
        self._analyser = analyser
        self.hasher = hasher

    @property
    def analyser(self):
        if self._analyser is None:
            from .local.local_analysis import LocalAnalysis
            self._analyser = LocalAnalysis()
        return self._analyser

    def analyse_new(self, paths: list) -> dict:
        """the local findings of the new feeds at once (LocalAnalysis.analyse_many: parallel processes), keyed
        by path; an analyser without analyse_many (a test's fake): {} - ingest then analyses each copy"""
        many = getattr(self.analyser, "analyse_many", None)
        if many is None or not paths:
            return {}
        self.run_context.say(f"lokale Vorarbeit für {len(paths)} neue Stapel ...")
        return many(paths)

    def run(self, report: ScanReport) -> None:
        rc = self.run_context
        store = rc.store
        release = FeedRelease(store, SourceLocation(rc.ctx.data_dir, rc.ctx.quick_inbox))
        firsts = [s for s in rc.sources if not s.duplicate_of]
        findings = self.analyse_new([s.path for s in firsts if store.feed_by_sha(s.sha256) is None])
        for n, source in enumerate(firsts, 1):
            known = store.feed_by_sha(source.sha256) is not None
            feed = store.ingest(source.path, blocked=source.blocked, analyser=self.analyser, hasher=self.hasher,
                                sha256=source.sha256, findings=findings.get(source.path))
            report.feeds[feed.sha256] = feed
            if not known:
                report.new.append(feed.sha256)
            what = "schon im Cache" if known else "aufgenommen"
            rc.say(f"[{n}/{len(firsts)}] {what} {source.shown} als Stapel {feed.nr} ({feed.page_count} Seiten"
                   + (", gesperrt" if feed.blocked else "") + ")")
        for source in rc.sources:
            if not source.remove_after or source.sha256 not in report.feeds:
                continue
            try:
                if release.release(source):
                    report.removed.append(source.shown)
            except ScanError as e:
                log.warning("%s stays: %s", source.path, e)
                report.stays.append((source.shown, str(e)))
