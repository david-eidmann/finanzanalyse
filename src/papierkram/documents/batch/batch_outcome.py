"""The result of one request of a batch: custom_id, kind (succeeded|errored|canceled|expired), the answer as a
plain dict (only for succeeded) and the error's kind and text (scrubbed; only for errored). Only succeeded is
billed."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BatchOutcome:
    SUCCEEDED = "succeeded"
    KINDS = ("succeeded", "errored", "canceled", "expired")

    custom_id: str
    kind: str
    message: dict | None = None
    error: str = ""

    @property
    def succeeded(self) -> bool:
        return self.kind == self.SUCCEEDED
