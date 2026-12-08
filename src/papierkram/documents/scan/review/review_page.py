"""The review page of the scan stack: daten/scan/pruefung.html, one standalone file (thumbnails embedded as
JPEG data URIs, no network, no external files besides the relative links to the raw feeds and archived PDFs).

Every page place of the scan is shown exactly once, under its one final status (PageAccounting): an unclear
page at the top ("Was du dir ansehen solltest"), a document page in its document, a separator page under the
separators, an empty / privacy-pattern / duplicate page under "Aussortiert", a page of a document Gunnar took
out of the archive under "Von Gunnar entfernt" (with the reason and the way back). A status no section took (never
expected) lands in a last section with a warning - a page is never left out.

Gunnar marks pages and documents on the page itself (MarkingAssets: buttons, free text, kept in the browser,
downloaded as a JSON file); the marks read back with 'scan anmerkungen einlesen' show at their pages
(ReviewAnnotations). Built from the files only (store, plan, ledger, scan/anmerkungen.json; no API call); written atomically. Thumbnails are cached under
scan/vorschau/ (ThumbnailCache), so a rebuild after a fix command is fast."""
from __future__ import annotations

import logging
import time
from datetime import datetime

from ....core.atomic_writer import AtomicWriter
from ..grouping.page_accounting import PageAccounting
from ..grouping.scan_plan import ScanPlan
from ..local.page_renderer import PageRenderer
from ..annotations.annotation_file import AnnotationFile
from ..annotations.annotation_store import AnnotationStore
from ..scan_store import ScanStore
from .review_annotations import ReviewAnnotations
from .review_html import ReviewHtml
from .review_page_result import ReviewPageResult
from .thumbnail_cache import ThumbnailCache

log = logging.getLogger("papierkram.documents.scan")


class ReviewPage:
    def __init__(self, store: ScanStore, separator_mode: str = "danach", clock=None):
        self.store = store
        self.separator_mode = separator_mode
        self.clock = clock or datetime.now

    def accounting(self, plan: ScanPlan | None = None) -> PageAccounting:
        plan = plan if plan is not None else ScanPlan.load(self.store.paths.plan_file)
        return PageAccounting.of_store(self.store, plan, self.separator_mode, feeds=len(self.store.feeds()))

    def write(self, plan: ScanPlan | None = None) -> ReviewPageResult:
        started = time.perf_counter()
        plan = plan if plan is not None else ScanPlan.load(self.store.paths.plan_file)
        places = self.store.places()
        accounting = PageAccounting.of_store(self.store, plan, self.separator_mode, feeds=len(self.store.feeds()),
                                             places=places)
        annotations = ReviewAnnotations(AnnotationStore.load(self.store.paths.annotations_file), plan, places,
                                        AnnotationFile.stack_id(self.store.feeds()))
        with PageRenderer() as renderer:
            thumbnails = ThumbnailCache(self.store.paths, renderer)
            html = ReviewHtml(self.store, plan, places, accounting, thumbnails, self.clock(), annotations).text()
        data = html.encode("utf-8")
        path = AtomicWriter(self.store.paths.review_file).write_bytes(data)
        summary = accounting.summary()
        result = ReviewPageResult(path=path, size=len(data), pages=len(places), rendered=thumbnails.rendered,
                                  seconds=time.perf_counter() - started, balanced=summary.balanced,
                                  problems=len(accounting.problems))
        log.info("review page %s: %d pages, %d bytes, %d rendered, %.1f s", path, result.pages, result.size,
                 result.rendered, result.seconds)
        return result
