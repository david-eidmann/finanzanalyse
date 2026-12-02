"""Base case of the review tests: an initialised data dir whose scan cache holds invented feeds (SyntheticScan,
FakeAnalyser classes by page number) ingested straight into the ScanStore, and a helper to write a plan.

Stack (refs):  1.1 1.2 1.3 (content)  1.4 (leer)  |  2.1 (= same bytes as 1.1: dublette)  2.2 (content)
               2.3 (sichtschutz)  |  3.1 3.2 (trenner slip)"""
from __future__ import annotations

import re

from documents.scan.scan_spine_case import FakeAnalyser, ScanSpineCase
from papierkram.documents.scan.grouping.plan_document import PlanDocument
from papierkram.documents.scan.grouping.scan_plan import ScanPlan
from papierkram.documents.scan.local.local_findings import LocalFindings


class ReviewCase(ScanSpineCase):
    REFS = ["1.1", "1.2", "1.3", "1.4", "2.1", "2.2", "2.3", "3.1", "3.2"]

    def setUp(self):
        super().setUp()
        s = self.scan
        first = s.text_page(lines=3)
        feeds = self.tmp / "feeds"
        feeds.mkdir()
        one = s.pdf(feeds / "Scan2026-12-01_100000.pdf", [first, s.text_page(lines=5), s.text_page(lines=7),
                                                        s.blank_page()])
        two = s.pdf(feeds / "Scan2026-12-01_100100.pdf", [first, s.text_page(lines=9), s.privacy_page()])
        three = s.pdf(feeds / "Scan2026-12-01_100200.pdf",
                      [s.separator("V1", "Beispiel"), s.blank_page(holes=True)])
        store = self.store()
        store.ingest(one, analyser=FakeAnalyser({4: LocalFindings.LEER_SICHER}))
        store.ingest(two, analyser=FakeAnalyser({3: LocalFindings.SICHTSCHUTZ}))
        store.ingest(three, analyser=FakeAnalyser({1: LocalFindings.TRENNER, 2: LocalFindings.TRENNER}))
        self.hash = {p.ref: p.record.hash for p in store.places()}

    def plan(self, *documents: list[str], **fields) -> ScanPlan:
        """documents as lists of refs; saved to scan/stapel.json"""
        plan = ScanPlan()
        for refs in documents:
            plan.put_document(PlanDocument(nr=plan.new_nr(), pages=tuple(self.hash[r] for r in refs), **fields))
        plan.save(self.store().paths.plan_file)
        return plan

    def page_html(self) -> str:
        return self.store().paths.review_file.read_text(encoding="utf-8")

    def refs_shown(self, html: str) -> list[str]:
        return re.findall(r'data-ref="([^"]+)"', html)
