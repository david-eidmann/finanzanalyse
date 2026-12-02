"""The intake's retry policy (RetryingTranscriber: 429/5xx/connection lost with back-off and jitter, a 429
pauses all workers, 401/403 and everything else raised at once) for any scan call - not a copy: it reuses the
class and only offers its retry loop for a call that is not a transcription."""
from __future__ import annotations

from typing import Callable, TypeVar

from ...intake.retrying_transcriber import RetryingTranscriber

T = TypeVar("T")


class ScanCallRetry(RetryingTranscriber):
    def call(self, name: str, call: Callable[[], T]) -> T:
        return self._retried(name, call)
