"""A Transcriber around the API transcriber that retries what may succeed later.

An ApiCallError with retryable set (rate limit 429, overload 529 and other 5xx, a lost connection)
is retried up to RETRIES times with exponential back-off and jitter: BASE_DELAY * 2**n seconds
(at most MAX_DELAY), times a random factor between 0.5 and 1. A 429 also sets a pause shared by all
workers of the run: every call waits until it has passed, so the run as a whole slows down instead of
hammering the limit with parallel calls. Everything else - a refused key (401/403), a bad request, a
refusal, a truncated answer - is raised at once. The last error is raised after the last retry.

Thread-safe: one instance serves all worker threads of a run (the pause is guarded by a lock).
sleep, clock and random are injectable, so tests never wait."""
from __future__ import annotations

import logging
import random
import threading
import time
from typing import Callable

from ..transcription.errors import ApiAuthenticationError, ApiCallError
from ..transcription.name_question import NameQuestion
from ..transcription.name_verdict import NameVerdict
from ..transcription.transcriber import Transcriber
from ..transcription.transcription_request import TranscriptionRequest
from ..transcription.transcription_result import TranscriptionResult

log = logging.getLogger("finanzanalyse.documents.intake")


class RetryingTranscriber(Transcriber):
    RETRIES = 5
    BASE_DELAY = 2.0            # seconds
    MAX_DELAY = 60.0
    RATE_LIMIT = 429

    def __init__(self, inner: Transcriber, sleep: Callable[[float], None] | None = None,
                 clock: Callable[[], float] | None = None, rand: Callable[[], float] | None = None):
        self.inner = inner
        self._sleep = sleep or self.wait
        self._clock = clock or self.now
        self._rand = rand or random.random
        self._lock = threading.Lock()
        self._pause_until = 0.0
        self.retries = 0            # retries made in this run (all workers)

    @staticmethod
    def wait(seconds: float) -> None:
        """the real sleep (tests patch this or inject sleep=)"""
        time.sleep(seconds)

    @staticmethod
    def now() -> float:
        """the real clock (tests patch this together with wait)"""
        return time.monotonic()

    @property
    def source(self) -> str:
        return self.inner.source

    @property
    def model(self) -> str:
        return self.inner.model

    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        return self._retried(request.file_name, lambda: self.inner.transcribe(request))

    def classify_names(self, question: NameQuestion) -> NameVerdict:
        return self._retried(question.label, lambda: self.inner.classify_names(question))

    def _retried(self, name: str, call):
        attempt = 0
        while True:
            self._honour_pause()
            try:
                return call()
            except ApiAuthenticationError:
                raise
            except ApiCallError as e:
                if not e.retryable or attempt >= self.RETRIES:
                    raise
                delay = min(self.MAX_DELAY, self.BASE_DELAY * 2 ** attempt) * (0.5 + self._rand() / 2)
                attempt += 1
                log.info("%s: retry %d/%d in %.1f s (%s)", name, attempt, self.RETRIES, delay, e)
                with self._lock:
                    self.retries += 1
                    if e.status == self.RATE_LIMIT:     # all workers wait: _honour_pause at the loop start
                        self._pause_until = max(self._pause_until, self._clock() + delay)
                        continue
                self._sleep(delay)

    def _honour_pause(self) -> None:
        with self._lock:
            wait = self._pause_until - self._clock()
        if wait > 0:
            self._sleep(wait)
