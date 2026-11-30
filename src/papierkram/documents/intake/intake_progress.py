"""One progress line per finished file while a real intake runs (not with --json), e.g.
'[12/1021] neu Rechnung.pdf 2 S. 0,04 USD (Summe 1,23 USD)'. The sum is the measured cost of all
calls of this run so far (failed ones with tokens included)."""
from __future__ import annotations

from decimal import Decimal
from typing import Callable

from .cost_estimate import CostEstimate
from .intake_file_result import IntakeFileResult


class IntakeProgress:
    def __init__(self, emit: Callable[[str], None], total: int):
        self.emit = emit
        self.total = total

    def file_done(self, number: int, r: IntakeFileResult, measured: Decimal) -> None:
        self.emit(self.line(number, r, measured))

    def line(self, number: int, r: IntakeFileResult, measured: Decimal) -> str:
        S = IntakeFileResult
        head = f"[{number}/{self.total}]"
        name = r.file_name
        if r.status == S.STORED and r.version_of:
            return f"{head} Fassung {name} (von {r.version_of[:8]}, ohne API)"
        if r.status == S.STORED:
            pages = f" {r.pages} S." if r.pages else ""
            cost = f" {CostEstimate.text(r.cost_usd)}" if r.cost_usd is not None else (
                " lokal" if r.route == "lokal" else "")
            return f"{head} neu {name}{pages}{cost} (Summe {CostEstimate.text(measured)})"
        if r.status == S.KNOWN:
            return f"{head} schon da {name}"
        if r.status == S.WAITING:
            return f"{head} wartet {name} ({r.note or r.wait_reason})"
        cost = f", {CostEstimate.text(r.cost_usd)}" if r.cost_usd else ""
        return f"{head} fehlgeschlagen {name}{cost} (Summe {CostEstimate.text(measured)})"
