"""What the fix commands 'scan trennen|verbinden|seite|trenner' share: they hold the archive's run lock (like
every writing command), load the plan and a PlanEditor over the page sequence, and after the operation save
the plan, rewrite the review page and show Gunnar the affected documents as they are now.

    with PlanFix(ctx) as fix:
        new = fix.editor.split("D12", "12.5")
        return fix.finish("...", [12, new.nr])
A wrong reference is a ScanError from the editor: nothing is saved."""
from __future__ import annotations

from ..grouping.page_accounting import PageAccounting
from ..grouping.plan_editor import PlanEditor
from ..grouping.scan_plan import ScanPlan
from ..scan_settings import ScanSettings
from ..scan_store import ScanStore
from ...intake.archive_run_lock import ArchiveRunLock
from .review_page import ReviewPage


class PlanFix:
    def __init__(self, ctx):
        self.ctx = ctx
        self.store = ScanStore(ctx.data_dir)
        self.settings = ScanSettings.from_config(ctx.config)
        self._lock = ArchiveRunLock(ctx.data_dir)
        self.plan: ScanPlan | None = None
        self.editor: PlanEditor | None = None

    def __enter__(self) -> "PlanFix":
        self._lock.__enter__()
        try:
            self.plan = ScanPlan.load(self.store.paths.plan_file)
            self.places = self.store.places()
            self.editor = PlanEditor(self.plan, self.places)
        except BaseException:
            self._lock.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc) -> None:
        self._lock.__exit__(*exc)

    def finish(self, done: str, documents: list[int], notes: list[str] = (), after_save=None) -> int:
        """after_save: called once the plan is saved, before the review page is rewritten (e.g. to save the
        marks of 'scan anmerkungen anwenden', so the page shows them done)"""
        out = self.ctx.output
        self.plan.save(self.store.paths.plan_file)
        if after_save is not None:
            after_save()
        result = ReviewPage(self.store, self.settings.separator_side).write(self.plan)
        accounting = PageAccounting.of_store(self.store, self.plan, self.settings.separator_side,
                                             feeds=len(self.store.feeds()), places=self.places)
        out.info(f"Gunnar, {done}.")
        for nr in dict.fromkeys(documents):
            out.line("  " + self.describe(accounting, nr))
        for note in notes:
            out.line(f"  {note}")
        if accounting.problems:
            out.warn("Gunnar, der Stapelplan hat Widersprüche: " + "; ".join(accounting.problems))
        out.line("  Der nächste 'papierkram scan lauf' erneuert Kopf und Ablage der geänderten Dokumente.")
        out.line(f"  {result.line()}")
        return 0

    def describe(self, accounting: PageAccounting, nr: int) -> str:
        document = self.plan.document(nr)
        if document is None:
            return f"D{nr}: aufgelöst (keine Seite mehr)"
        pages = accounting.document_pages(nr)
        label = accounting.chunks.label(nr)
        chunk = ("Bereich offen (Trennblatt noch nicht gescannt)" if label.open
                 else f"Bereich {label.code}" if label.code else f"Trennblatt {label.separator_ref} ohne Kürzel")
        title = document.title or "(ohne Titel - kommt mit dem nächsten Lauf)"
        refs = ", ".join(s.ref + (f" ({s.rotation}°)" if s.rotation else "") for s in pages) or "keine Seite"
        return f"D{nr}: {len(pages)} Seite(n) {refs} - {title} - {chunk}"
