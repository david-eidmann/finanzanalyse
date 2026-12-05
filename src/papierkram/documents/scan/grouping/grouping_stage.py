"""Stage 'ordnen' of 'scan lauf': the Grouper over the whole page cache, the new plan written to
scan/stapel.json, its accounting summary in the run report.

- Only read pages are offered; pages of blocked feeds never (FILE files them locally), pages not read yet
  (a budget stop in 'lesen') stay out and are counted in the report - a later run groups them.
- Budget: what the run may still spend (ScanRunContext.budget_left: --budget minus what this run paid
  directly minus what it submitted to batches); before every paid call its estimate must fit (RunBudget), else
  the stage stops: the plan is NOT rewritten from a half grouping, every answer paid so far is in scan/fenster/,
  a rerun continues from there (report.stopped, no failure).
- Batch (ScanBatch, stage 'ordnen'): while the run has a batch switch (rc.batch.active), the gate is put in
  front of the transcriber (make_client) and handed to the Grouper; it SUBMITS with --batch (rc.batch.submits:
  one switch for reading, grouping and headers), otherwise it takes fetched answers, waits for open ones and
  sends the rest direct; when a call fails, what other piles queued this round is still submitted. A pile
  that waits (GroupingBatchWait) is handled like a budget stop: the plan is not rewritten, what the grouping queued is submitted (rc.batch.submit, its estimate at the batch price),
  report.stopped names the wait (no failure). flush() after the stage, also when it fails (only answers the
  grouping stored leave the inbox); a grouping that ran to its end settles ('ordnen': fetched answers nobody
  took - a window that changed meanwhile - are removed with a note; paid and booked when fetched).
- The API client is built only when a call is really sent (LazyGroupingModel; patch point make_client),
  so a run that finds every window in the cache needs no key. --lokal: nothing is grouped.
- Clarification images: LOCAL's PageRenderer, upright (the page's rotation), long edge IMAGE_EDGE.
- Pseudonymised: the run's Pseudonymiser (settings.toml [pseudonym]/[privat], as for every text call of the
  archive) masks every text-only call (GroupingCall); a broken table fails the stage before anything is sent
  (GroupingPseudonymError), a run whose windows are all cached never needs it."""
from __future__ import annotations

import logging
from decimal import Decimal

from ...batch.batch_error import BatchError
from ...intake.run_budget import RunBudget
from ...pseudonym.pseudonymiser import Pseudonymiser
from ...transcription.errors import TranscriptionError
from ..local.page_renderer import PageRenderer
from ..scan_report import ScanReport
from ..scan_run_context import ScanRunContext
from .grouper import Grouper
from .grouping_batch_wait import GroupingBatchWait
from .grouping_budget_stop import GroupingBudgetStop
from .grouping_cost_estimate import GroupingCostEstimate
from .grouping_stage_report import GroupingStageReport
from .lazy_grouping_model import LazyGroupingModel
from .page_accounting import PageAccounting
from .page_view import PageView
from .scan_model_adapter import ScanModelAdapter
from .scan_plan import ScanPlan
from .window_cache import WindowCache

log = logging.getLogger("papierkram.documents.scan.grouping")


class GroupingStage:
    name = "ordnen"
    ASKED = ("ordnen", "ordnen_klaeren")     # the ledger stages of its calls (Grouper, Clarifier)
    IMAGE_EDGE = 1400
    NOT_CONTENT = ("leer", "leer_sicher", "sichtschutz", "trenner")

    def __init__(self, run: ScanRunContext):
        self.rc = run

    def make_client(self):
        """the real model seam (same key source and endpoint as every API call of the program), with the run's
        batch gate of this stage in front (none when the run has no batch switch)"""
        from ...transcription.transcriber_factory import TranscriberFactory
        transcriber = TranscriberFactory.create(self.rc.ctx, None, local=False)
        self.rc.batch.attach(transcriber, self.name)
        return ScanModelAdapter(transcriber)

    def _submit_anyway(self, grouper: Grouper, report: ScanReport) -> None:
        """the grouping failed: what other piles queued this round is still submitted (else the round is lost); a
        failure of that submit is named in the report - the grouping's own error is the one raised"""
        try:
            self.rc.batch.submit(self.name, grouper.report.batch_queued_usd)
        except (BatchError, TranscriptionError) as e:
            report.notes.append(f"Ordnen: Einreichen nach dem Fehler gescheitert ({e})")

    def run(self, report: ScanReport) -> None:
        if self.rc.options.local:
            report.notes.append("--lokal: keine Ordnung (nichts an die API)")
            return
        store, settings = self.rc.store, self.rc.settings
        places = store.places()
        views = PageView.all(places)
        blocked = sum(1 for v in views if v.blocked)
        unread = sum(1 for v in views if not v.blocked and v.answer is None and v.kind not in self.NOT_CONTENT)
        limit = max(Decimal(0), self.rc.budget_left(report))
        budget = RunBudget(limit, GroupingCostEstimate())
        gate = self.rc.batch.gate(self.name)
        by_hash = {p.record.hash: p for p in places}
        with PageRenderer() as renderer:
            def image(view: PageView) -> bytes | None:
                place = by_hash[view.hash]
                return renderer.jpeg(store.raw_path(place.feed), place.number, self.IMAGE_EDGE, view.rotation)

            grouper = Grouper(LazyGroupingModel(self.make_client), WindowCache(store.paths.windows),
                              model=settings.group_model, clarify_model=settings.clarify_model, image_source=image,
                              ledger=store.ledger, budget=budget,
                              pseudonymiser=Pseudonymiser.from_config(self.rc.ctx.config), gate=gate)
            self.rc.say("Ordnen: Seiten zu Dokumenten ...")
            try:
                try:
                    plan, grouping = grouper.run(places, ScanPlan.load(store.paths.plan_file))
                    halt = None
                except (GroupingBudgetStop, GroupingBatchWait) as stop:
                    halt = stop
                except Exception:
                    if gate is not None:
                        self._submit_anyway(grouper, report)
                    raise
                if gate is not None:
                    self.rc.batch.submit(self.name, grouper.report.batch_queued_usd)
            finally:
                if gate is not None:
                    self.rc.batch.flush()
            if halt is None and gate is not None:
                self.rc.batch.settle(self.name, self.ASKED)
            if halt is not None:
                text = str(halt)
                if isinstance(halt, GroupingBatchWait):
                    text = self.rc.batch.wait_text(self.name)
                report.stage_reports[self.name] = GroupingStageReport(grouper.report, None, unread, blocked, text)
                report.stopped = text
                return
        plan.save(store.paths.plan_file)
        summary = PageAccounting.of_store(store, plan, settings.separator_side, places=places).summary()
        report.stage_reports[self.name] = GroupingStageReport(grouping, summary, unread, blocked)
