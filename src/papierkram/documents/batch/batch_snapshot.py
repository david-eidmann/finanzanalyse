"""The state of one batch at Anthropic as MessageBatchApi read it: id, processing status
(in_progress|canceling|ended), the times as ISO text ('' when unknown) and the request counts
(processing, succeeded, errored, canceled, expired). has_results: false for an ended batch whose results can no
longer be fetched (results_url empty: older than 29 days, or deleted)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BatchSnapshot:
    ENDED = "ended"

    id: str
    status: str
    created_at: str = ""
    expires_at: str = ""
    ended_at: str = ""
    counts: dict = field(default_factory=dict)
    has_results: bool = True

    @property
    def ended(self) -> bool:
        return self.status == self.ENDED
