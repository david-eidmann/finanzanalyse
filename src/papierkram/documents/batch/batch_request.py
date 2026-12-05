"""One request of a batch: its slot (identity, compat, ledger stage and key), the name for messages ('Seite 3.2',
'D12') and - only while it waits in the outbox - its parameters in the batch's wire form
(MessageBatchApi.wire_params). In the book and the inbox only slot and name are kept, never the parameters."""
from __future__ import annotations

from dataclasses import dataclass

from .batch_slot import BatchSlot


@dataclass(frozen=True)
class BatchRequest:
    slot: BatchSlot
    name: str = ""
    params: dict | None = None

    @property
    def key(self) -> str:
        return self.slot.key

    @property
    def subject(self) -> str:
        return self.slot.subject
