"""The interface every transcriber implements (Claude API, local text layer, the test fake)."""
from __future__ import annotations

from abc import ABC, abstractmethod

from .transcription_request import TranscriptionRequest
from .transcription_result import TranscriptionResult


class Transcriber(ABC):
    @property
    @abstractmethod
    def source(self) -> str:
        """'api' or 'lokal' - what TranscriptionResult.quelle will say"""

    @property
    @abstractmethod
    def model(self) -> str:
        """the model used when a request names none ("" for the local transcriber)"""

    @abstractmethod
    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        """the full transcript and metadata of one file; raises a TranscriptionError subclass
        (never returns a partial transcript)"""
