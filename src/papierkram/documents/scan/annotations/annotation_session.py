"""What the 'scan anmerkungen ...' commands share: the scan store with its places, the plan, the stored marks,
the page accounting and where each mark sits now (AnnotationTargets). With lock=True it holds the archive's run
lock (like every writing scan command); finish() saves the marks and rewrites the review page, so Gunnar sees
the new state of his marks there."""
from __future__ import annotations

from datetime import datetime

from ...intake.archive_run_lock import ArchiveRunLock
from ..grouping.page_accounting import PageAccounting
from ..grouping.scan_plan import ScanPlan
from ..review.review_page import ReviewPage
from ..scan_error import ScanError
from ..scan_settings import ScanSettings
from ..scan_store import ScanStore
from .annotation_file import AnnotationFile
from .annotation_plan_view import AnnotationPlanView
from .annotation_planner import AnnotationPlanner
from .annotation_store import AnnotationStore
from .annotation_targets import AnnotationTargets


class AnnotationSession:
    def __init__(self, ctx, lock: bool = False):
        self.ctx = ctx
        self.store = ScanStore(ctx.data_dir)
        self.settings = ScanSettings.from_config(ctx.config)
        self._lock = ArchiveRunLock(ctx.data_dir) if lock else None

    def __enter__(self) -> "AnnotationSession":
        if self._lock is not None:
            self._lock.__enter__()
        try:
            feeds = self.store.feeds()
            if not feeds:
                raise ScanError("Noch kein Scan-Stapel im Speicher - es gibt keine Prüfseite und keine Anmerkungen")
            self.stack_id = AnnotationFile.stack_id(feeds)
            self.places = self.store.places()
            self.plan = ScanPlan.load(self.store.paths.plan_file)
            self.annotations = AnnotationStore.load(self.store.paths.annotations_file)
            self.accounting = PageAccounting.of_store(self.store, self.plan, self.settings.separator_side,
                                                      feeds=len(feeds), places=self.places)
            self.targets = AnnotationTargets(self.places, self.plan, self.accounting)
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc) -> None:
        if self._lock is not None:
            self._lock.__exit__(*exc)

    @staticmethod
    def now() -> str:
        return datetime.now().isoformat(timespec="seconds")

    def preview(self, annotations) -> AnnotationPlanView:
        """the plan of these marks, run on a copy of the scan plan (nothing is saved): exactly what
        'anwenden --ja' would do now"""
        copy = ScanPlan.from_dict(self.plan.to_dict())
        return AnnotationPlanView(AnnotationPlanner(self.places, copy).run(list(annotations)), self.targets)

    def finish(self):
        """save the marks, rewrite the review page; the ReviewPageResult"""
        self.annotations.save(self.store.paths.annotations_file)
        return ReviewPage(self.store, self.settings.separator_side).write(self.plan)
