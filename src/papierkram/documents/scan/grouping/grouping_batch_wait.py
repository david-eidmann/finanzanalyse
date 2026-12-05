"""The grouping waits for the Message Batches API ('scan lauf --batch', or a batch still open): at least one
pile's next window or clarification was queued for the next submit or sits in an open batch (one window per pile
and round: a pile of 100 pages needs about 3 rounds plus one for its clarifications). Not a failure:
the other piles went on, every answer taken so far is cached (scan/fenster/), the plan is not rewritten from a
half grouping; the same command fetches the answers later and goes on from there (GroupingStage submits what
was queued and names the wait in report.stopped)."""
from ..scan_error import ScanError


class GroupingBatchWait(ScanError):
    def __init__(self, piles: int):
        super().__init__(f"Ordnung wartet auf Batch: {piles} Stapelteil(e)")
        self.piles = piles
