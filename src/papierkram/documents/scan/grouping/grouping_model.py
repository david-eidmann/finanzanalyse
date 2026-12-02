"""The seam to the model for the grouping: one structured call (system text, content blocks, json schema,
effort) that returns the parsed answer and its TranscriptionUsage. Agent AI's scan client satisfies it
(ScanModelAdapter wraps it); tests pass a fake. A call that was made but whose answer cannot be used at
all (refusal, max_tokens) raises; the grouping lets that propagate (the run is resumable, windows are
cached)."""
from __future__ import annotations

from typing import Protocol


class GroupingModel(Protocol):
    def ask(self, *, model: str, system: str, content: list[dict], schema: dict, effort: str,
            max_tokens: int) -> tuple[dict, object]:
        """-> (answer dict matching schema, TranscriptionUsage)"""
        ...
