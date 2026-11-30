"""One file to transcribe and everything the transcriber needs to know about it.

media_type: from DocumentMediaType.of(path). model: None = the transcriber's model (factory
default / settings). local_text, pages: from LocalTextExtractor if the caller already ran it
(the API transcriber counts PDF pages itself when pages is None). known_tags: the tag catalogue
as (name, description) pairs, in catalogue order - it goes into the static prompt part.

page_range: set only by RangedTranscriber - this call writes down the pages first..last of the whole
document (pages must be its page count); the whole PDF is still sent. local_unreadable: the local
reader could not open this PDF (DocumentReader); pages None then means "unknown" and the API
transcriber never opens the file again to count them."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .document_media_type import DocumentMediaType
from .page_range import PageRange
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
    page_range: PageRange | None = None
    local_unreadable: bool = False

    def __post_init__(self):
        object.__setattr__(self, "path", Path(self.path))
        if self.page_range is not None:
            if self.media_type != DocumentMediaType.PDF or self.pages is None or self.page_range.last > self.pages:
                raise ValueError(f"{self.file_name}: page range {self.page_range} needs a PDF with a known page "
                                 f"count of at least {self.page_range.last} (pages={self.pages})")

    @property
    def file_name(self) -> str:
        return self.path.name
