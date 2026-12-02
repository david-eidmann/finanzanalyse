"""The plan as the filing stages read it: stapel.json, the page accounting over the global page sequence
(pages of a document in reading order with their final rotation, chunk labels) and the page places by ref."""
from __future__ import annotations

from ..grouping.page_accounting import PageAccounting
from ..grouping.plan_document import PlanDocument
from ..grouping.scan_plan import ScanPlan
from ..scan_store import ScanStore
from .planned_pages import PlannedPages


class PlanView:
    def __init__(self, store: ScanStore, separator_side: str):
        self.store = store
        self.separator_side = separator_side
        self.plan = ScanPlan.load(store.paths.plan_file)
        self.reload()

    def reload(self) -> None:
        """after a change of the plan's documents: accounting and labels anew"""
        self.places = self.store.places()
        self.by_ref = {p.ref: p for p in self.places}
        self.accounting = PageAccounting(self.places, self.plan, separator_mode=self.separator_side)

    def pages(self, doc: PlanDocument) -> PlannedPages:
        return PlannedPages(self.store, self.accounting.document_pages(doc.nr), self.by_ref)

    def put(self, doc: PlanDocument) -> None:
        """replace the document and save the plan at once (a crash never loses a filing)"""
        self.plan.put_document(doc)
        self.plan.save(self.store.paths.plan_file)

    def save(self) -> None:
        self.plan.save(self.store.paths.plan_file)
