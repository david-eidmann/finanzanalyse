"""The dry run of 'scan lauf': the collected feeds looked at straight from their source files - nothing copied,
nothing written, nothing sent. A feed already in the cache is taken from its records; any other is hashed
(PageHasher) and analysed locally (LocalAnalysis) - a page already in the cache (same hash) counts as read.
Fills report.preview: feeds, pages, pages per local class, separators found ('<feed>' S.<page>), pages read in
the cache, the cost estimate of the reading (AI's ReadingEstimate over the pages that would be sent; a blocked
feed sends nothing)."""
from __future__ import annotations

import logging
from collections import Counter

from .scan_report import ScanReport
from .scan_run_context import ScanRunContext

log = logging.getLogger("papierkram.documents.scan")


class ScanPreview:
    def __init__(self, run: ScanRunContext, analyser=None, hasher=None):
        self.rc = run
        self._analyser = analyser
        self._hasher = hasher

    def fill(self, report: ScanReport) -> None:
        store = self.rc.store
        kinds, separators, read, known, pages = Counter(), [], 0, 0, 0
        to_send = []            # (LocalFindings, cached PageRecord | None) of the pages a real run may send
        firsts = [s for s in self.rc.sources if not s.duplicate_of]
        new = [s.path for s in firsts if store.feed_by_sha(s.sha256) is None]
        many = getattr(self.analyser, "analyse_many", None)
        analysed = many(new) if many is not None and new else {}
        for n, source in enumerate(firsts, 1):
            feed = store.feed_by_sha(source.sha256)
            if feed is not None:
                known += 1
                records = [store.page(h) for h in feed.pages]
                findings = [r.local for r in records]
            else:
                hashes = self.hasher.hashes(source.path)
                findings = analysed.get(source.path) or self.analyser.analyse(source.path)
                records = [store.page(h) for h in hashes]
            self.rc.say(f"[{n}/{len(firsts)}] angesehen {source.shown} ({len(findings)} Seiten)")
            for number, (local, record) in enumerate(zip(findings, records), 1):
                pages += 1
                kinds[local.kind] += 1
                if local.kind == local.TRENNER:
                    separators.append(f"{source.shown} S.{number}")
                if record is not None and record.read:
                    read += 1
                if not source.blocked:
                    to_send.append((local, record))
        report.preview = {"stapel": len(firsts), "seiten": pages, "klassen": dict(kinds), "trenner": separators,
                          "gelesen": read, "bekannt": known, "zu_senden": len(to_send),
                          **self._estimate(to_send)}

    def _estimate(self, to_send: list) -> dict:
        try:
            from .ai.reading_estimate import ReadingEstimate
        except ModuleNotFoundError:
            return {"schaetzung": "noch nicht gebaut (ReadingEstimate fehlt)", "schaetzung_usd": None}
        estimate = ReadingEstimate(self.rc.settings, thorough=self.rc.options.thorough).of(to_send)
        return {"schaetzung": estimate.text(), "schaetzung_usd": str(estimate.usd)}

    @property
    def analyser(self):
        if self._analyser is None:
            from .local.local_analysis import LocalAnalysis
            self._analyser = LocalAnalysis()
        return self._analyser

    @property
    def hasher(self):
        if self._hasher is None:
            from .local.page_hasher import PageHasher
            self._hasher = PageHasher()
        return self._hasher
