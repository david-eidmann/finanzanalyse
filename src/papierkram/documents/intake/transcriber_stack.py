"""The one way the API transcriber is layered (design 'Vollständigkeit' 5), for the intake and for
'dokumente transkribieren':

    RangedTranscriber(RetryingTranscriber(ClaudeTranscriber), max_tokens, gate)

- RetryingTranscriber below: a retry repeats ONE call (one page range), never the parts already paid;
- RangedTranscriber above: a long PDF in page ranges, ONE result (or one failure carrying the usage
  of all calls); a short document is exactly today's single call;
- max_tokens: the ClaudeTranscriber's own output limit - the planner plans the ranges with the same
  number ([dokumente] max_output_tokens). A transcriber built with another limit is refused before
  anything is sent: a part planned for 64000 tokens would fail its own check in a smaller one.
A local transcriber is never wrapped. gated() gives the same stack with the gate of one document
(the run budget between its calls)."""
from __future__ import annotations

from typing import Callable

from ..transcription.ranged_transcriber import Gate, RangedTranscriber
from ..transcription.transcriber import Transcriber
from .intake_error import IntakeError
from .retrying_transcriber import RetryingTranscriber


class TranscriberStack:
    @staticmethod
    def api(created: Transcriber, max_tokens: int,
            sleep: Callable[[float], None] | None = None) -> Transcriber:
        """the API transcriber as the run uses it; anything not 'api' comes back unchanged"""
        if created.source != "api":
            return created
        own = getattr(created, "max_tokens", None)
        if own is not None and own != max_tokens:
            raise IntakeError(f"interner Fehler: API-Transkribierer mit max_tokens {own}, geplant wird mit "
                              f"{max_tokens} - nichts gesendet")
        return RangedTranscriber(RetryingTranscriber(created, sleep=sleep), max_tokens)

    @staticmethod
    def gated(transcriber: Transcriber, gate: Gate | None) -> Transcriber:
        """the same stack, asking gate between the calls of one document (shares the retrying layer)"""
        if gate is None or not isinstance(transcriber, RangedTranscriber):
            return transcriber
        return RangedTranscriber(transcriber.inner, transcriber.max_tokens, gate)

    @staticmethod
    def retries(transcriber: Transcriber | None) -> int:
        """the retried calls of the stack's RetryingTranscriber (0 without one)"""
        while transcriber is not None and not isinstance(transcriber, RetryingTranscriber):
            transcriber = getattr(transcriber, "inner", None)
        return transcriber.retries if transcriber is not None else 0
