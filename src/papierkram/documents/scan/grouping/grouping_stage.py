"""Stage 'ordnen' of 'scan lauf': the Grouper over the whole page cache, the new plan written to
scan/stapel.json, its accounting summary in the run report.

- Only read pages are offered; pages of blocked feeds never (FILE files them locally), pages not read yet
  (a budget stop in 'lesen') stay out and are counted in the report - a later run groups them.
- Budget: the run's --budget minus what this run has spent so far (ledger); before every paid call its
  estimate must fit (RunBudget), else the stage stops: the plan is NOT rewritten from a half grouping, every
  answer paid so far is in scan/fenster/, a rerun continues from there (report.stopped, no failure).
- The API client is built only when a call is really sent (LazyGroupingModel; patch point make_client),
  so a run that finds every window in the cache needs no key. --lokal: nothing is grouped.
- Clarification images: LOCAL's PageRenderer, upright (the page's rotation), long edge IMAGE_EDGE.
- Pseudonymised: the run's Pseudonymiser (settings.toml [pseudonym]/[privat], as for every text call of the
  archive) masks every text-only call (GroupingCall); a broken table fails the stage before anything is sent
  (GroupingPseudonymError), a run whose windows are all cached never needs it."""
from __future__ import annotations

import logging
from decimal import Decimal

from ...intake.run_budget import RunBudget
from ...pseudonym.pseudonymiser import Pseudonymiser
from ..local.page_renderer import PageRenderer
from ..scan_report import ScanReport
from ..scan_run_context import ScanRunContext
from .grouper import Grouper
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
    IMAGE_EDGE = 1400
    NOT_CONTENT = ("leer", "leer_sicher", "sichtschutz", "trenner")

    def __init__(self, run: ScanRunContext):
        self.rc = run

    def make_client(self):
        """the real model seam (same key source and endpoint as every API call of the program)"""
        from ...transcription.transcriber_factory import TranscriberFactory
        return ScanModelAdapter(TranscriberFactory.create(self.rc.ctx, None, local=False))

    def run(self, report: ScanReport) -> None:
        if self.rc.options.local:
            report.notes.append("--lokal: keine Ordnung (nichts an die API)")
            return
        store, settings = self.rc.store, self.rc.settings
        places = store.places()
        views = PageView.all(places)
        blocked = sum(1 for v in views if v.blocked)
        unread = sum(1 for v in views if not v.blocked and v.answer is None and v.kind not in self.NOT_CONTENT)
        spent = report.cost
        limit = max(Decimal(0), Decimal(self.rc.options.budget) - spent)
        budget = RunBudget(limit, GroupingCostEstimate())
        by_hash = {p.record.hash: p for p in places}
        with PageRenderer() as renderer:
            def image(view: PageView) -> bytes | None:
                place = by_hash[view.hash]
                return renderer.jpeg(store.raw_path(place.feed), place.number, self.IMAGE_EDGE, view.rotation)

            grouper = Grouper(LazyGroupingModel(self.make_client), WindowCache(store.paths.windows),
                              model=settings.group_model, clarify_model=settings.clarify_model, image_source=image,
                              ledger=store.ledger, budget=budget,
                              pseudonymiser=Pseudonymiser.from_config(self.rc.ctx.config))
            self.rc.say("Ordnen: Seiten zu Dokumenten ...")
            try:
                plan, grouping = grouper.run(places, ScanPlan.load(store.paths.plan_file))
            except GroupingBudgetStop as stop:
                stage = GroupingStageReport(grouper.report, None, unread, blocked, str(stop))
                report.stage_reports[self.name] = stage
                report.stopped = str(stop)
                return
        plan.save(store.paths.plan_file)
        summary = PageAccounting.of_store(store, plan, settings.separator_side, places=places).summary()
        report.stage_reports[self.name] = GroupingStageReport(grouping, summary, unread, blocked)
