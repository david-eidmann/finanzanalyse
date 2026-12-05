"""Everything a stage of 'scan lauf' gets: the app context, the store, the settings, the options, the progress
line writer (None: quiet) and the feeds collected for this run. A stage is built as Stage(run_context) and
has `name` and `run(report)` (ScanRun).

batch: the run's batch switch (ScanBatch, built on first use, needs no key). budget_left(report): what the paid
stages may still spend - the budget minus what this run paid directly (report.direct_cost, the ledger lines of
this run without the batch mark; report.cost where the report does not have it) minus the estimates of what
this run submitted to batches (ScanBatch.committed: the share of every batch entry created or left unclear, also
when a later part of the submit failed). What a batch really costs is booked in the ledger when it is fetched and
is not checked against --budget again: the budget caps the estimate."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable

from .feed_source import FeedSource
from .scan_batch import ScanBatch
from .scan_run_options import ScanRunOptions
from .scan_settings import ScanSettings
from .scan_store import ScanStore


@dataclass
class ScanRunContext:
    ctx: object
    store: ScanStore
    settings: ScanSettings
    options: ScanRunOptions
    progress: Callable[[str], None] | None = None
    sources: list[FeedSource] = field(default_factory=list)
    _batch: ScanBatch | None = field(default=None, init=False, repr=False)

    @property
    def batch(self) -> ScanBatch:
        if self._batch is None:
            self._batch = ScanBatch(self.ctx, self.store.paths, self.options, say=self.say)
        return self._batch

    def budget_left(self, report) -> Decimal:
        paid = getattr(report, "direct_cost", None)
        if paid is None:
            paid = report.cost
        committed = self._batch.committed if self._batch is not None else Decimal(0)
        return self.options.budget - paid - committed

    def say(self, text: str) -> None:
        if self.progress is not None:
            self.progress(text)
