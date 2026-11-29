"""One file to transcribe and everything the transcriber needs to know about it.

media_type: from DocumentMediaType.of(path). model: None = the transcriber's model (factory
default / settings). local_text, pages: from LocalTextExtractor if the caller already ran it
(the API transcriber counts PDF pages itself when pages is None). known_tags: the tag catalogue
as (name, description) pairs, in catalogue order - it goes into the static prompt part."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .transcription_hints import TranscriptionHints


@dataclass(frozen=True)
class TranscriptionRequest:
    path: Path
    media_type: str
    today: date
    model: str | None = None
    local_text: str | None = None
    pages: int | None = None
    hints: TranscriptionHints = field(default_factory=TranscriptionHints)
    known_tags: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "path", Path(self.path))

    @property
    def file_name(self) -> str:
        return self.path.name
