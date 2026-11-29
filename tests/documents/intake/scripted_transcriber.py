"""A thread-safe Transcriber for the parallel intake tests: per file name a script of outcomes
(results or exceptions, one per call, the last one repeats), optional hooks that run inside the
call (to block until other calls have started, or to release them), and a record of every call:
the file names in call order, the threads, and the most calls that were inside transcribe() at
the same time. No network, no real sleep - blocking waits on events with a timeout only."""
from __future__ import annotations

import threading
from typing import Callable

from finanzanalyse.documents.transcription.transcriber import Transcriber
from finanzanalyse.documents.transcription.transcription_request import TranscriptionRequest
from finanzanalyse.documents.transcription.transcription_result import TranscriptionResult
from support.fake_transcriber import FakeTranscriber

COST_ONE_PAGE = dict(input_tokens=3850, output_tokens=1420)     # exactly the estimate of one page


class ScriptedTranscriber(Transcriber):
    WAIT = 10.0         # seconds a hook may block before the test fails

    def __init__(self, default: TranscriptionResult | None = None):
        self.default = default or FakeTranscriber.result(**COST_ONE_PAGE)
        self.scripts: dict[str, list] = {}
        self.hooks: dict[str, Callable[[], None]] = {}
        self.calls: list[str] = []
        self.threads: list[str] = []
        self.entered: dict[str, threading.Event] = {}
        self._lock = threading.Lock()
        self._inside = 0
        self.max_inside = 0

    @property
    def source(self) -> str:
        return "api"

    @property
    def model(self) -> str:
        return "claude-sonnet-5-5"

    def event(self, name: str) -> threading.Event:
        with self._lock:
            return self.entered.setdefault(name, threading.Event())

    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        name = request.file_name
        with self._lock:
            self.calls.append(name)
            self.threads.append(threading.current_thread().name)
            self._inside += 1
            self.max_inside = max(self.max_inside, self._inside)
            script = self.scripts.get(name)
            outcome = (script.pop(0) if len(script) > 1 else script[0]) if script else None
        self.event(name).set()
        try:
            hook = self.hooks.get(name)
            if hook is not None:
                hook()
            if outcome is None:
                return self._result(request)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome
        finally:
            with self._lock:
                self._inside -= 1

    def _result(self, request: TranscriptionRequest) -> TranscriptionResult:
        import dataclasses
        return dataclasses.replace(self.default, titel=request.path.stem, kurzname=request.path.stem)

    def wait_entered(self, *names: str) -> None:
        for name in names:
            if not self.event(name).wait(self.WAIT):
                raise AssertionError(f"{name} never reached transcribe()")
