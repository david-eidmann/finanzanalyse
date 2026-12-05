"""Section 'batch' of 'papierkram scan stand' (ScanStatus.SECTIONS): the open batches of the scan run (stage,
requests, submitted, expiry, estimate, last known counts), the fetched answers not taken yet (already in the
ledger; ScanBatch's status_lines/status_dict - from the files only, no API, no key) and the ledger's part booked from
batches ('davon über Batch: N Aufrufe, X USD'). 'scan stand' fetches before while batches are open
(ScanStandCommand)."""
from __future__ import annotations

from ..intake.cost_estimate import CostEstimate
from .scan_batch import ScanBatch
from .scan_run_options import ScanRunOptions
from .scan_store import ScanStore


class ScanBatchStatus:
    def __init__(self, store: ScanStore):
        self.batch = ScanBatch(None, store.paths, ScanRunOptions())
        self.calls, self.usd = store.ledger.batch_total(store.ledger.entries())

    def lines(self) -> list[str]:
        lines = self.batch.status_lines()
        if self.calls:
            lines.append(f"  davon über Batch: {self.calls} Aufruf(e), {CostEstimate.text(self.usd)} (Batch-Preis)")
        return lines

    def to_dict(self) -> dict:
        return dict(self.batch.status_dict(), kosten_aufrufe=self.calls, kosten_usd=str(self.usd))
