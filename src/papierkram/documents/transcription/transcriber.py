"""The interface every transcriber implements (Claude API, local text layer, the test fake)."""
from __future__ import annotations

from abc import ABC, abstractmethod

from .errors import TranscriptionError
from .name_question import NameQuestion
from .name_verdict import NameVerdict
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

    def classify_names(self, question: NameQuestion) -> NameVerdict:
        """the name classification call (NamePrompt) - only an API transcriber makes it; raises a
        TranscriptionError subclass when it cannot answer"""
        raise TranscriptionError(f"{question.label}: Einordnung der Namen nur über die API möglich")
