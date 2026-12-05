"""One file to transcribe and everything the transcriber needs to know about it.

media_type: from DocumentMediaType.of(path). model: None = the transcriber's model (factory
default / settings). local_text, pages: from LocalTextExtractor if the caller already ran it
(the API transcriber counts PDF pages itself when pages is None). known_tags: the tag catalogue
as (name, description) pairs, in catalogue order - it goes into the static prompt part.

page_range: set only by RangedTranscriber - this call writes down the pages first..last of the whole
document (pages must be its page count); the whole PDF is still sent. local_unreadable: the local
reader could not open this PDF (DocumentReader); pages None then means "unknown" and the API
transcriber never opens the file again to count them.

extracted: the text a local reader (or a source that brings its own text, e.g. a mail body) got
for this document. Set -> the API transcriber makes a header-only call on that text and never sends
the file; the transcript is the extracted text. local_text is derived from it (None -> extracted.text;
a different local_text is a ValueError). It does not require media_type EXTRACTED: a source may bring
its ExtractedText with a staged file of any type. A page_range cannot go with it.

no_transcript: why a local document has no transcript (NoTranscript: scan, image, unreadable,
password, broken) - the local transcriber stores it without text and marks why; "" = it has one.

classification: the rules of regeln/einstufung.toml (ClassificationRules) - set, the prompt carries the rubric
and catalogue and the answer fills wichtigkeit and kategorie (ClassificationPrompt); None: the old prompt.

batch_slot: what the call asks for on the batch path (documents/batch/BatchSlot: subject and compat, set by the
caller that gates it, e.g. the header stage of 'scan lauf'); ClaudeTranscriber adds the fingerprint of the masking.
None: no identity of its own (the gate keys it by its parameters). Not part of the request sent."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING

from ..classification.classification_rules import ClassificationRules
from ..localtext.extracted_text import ExtractedText
from .document_media_type import DocumentMediaType
from .page_range import PageRange
from .transcription_hints import TranscriptionHints

if TYPE_CHECKING:
    from ..batch.batch_slot import BatchSlot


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
    extracted: ExtractedText | None = None
    no_transcript: str = ""
    classification: "ClassificationRules | None" = None     # rules -> the answer also classifies the document
    batch_slot: "BatchSlot | None" = None                    # the identity on the batch path (BatchSlot)

    def __post_init__(self):
        object.__setattr__(self, "path", Path(self.path))
        if self.extracted is not None:
            if self.local_text is None:
                object.__setattr__(self, "local_text", self.extracted.text)
            elif self.local_text != self.extracted.text:
                raise ValueError(f"{self.file_name}: local_text differs from extracted.text")
            if self.page_range is not None:
                raise ValueError(f"{self.file_name}: a header-only request (extracted) has no page range")
        if self.page_range is not None:
            if self.media_type != DocumentMediaType.PDF or self.pages is None or self.page_range.last > self.pages:
                raise ValueError(f"{self.file_name}: page range {self.page_range} needs a PDF with a known page "
                                 f"count of at least {self.page_range.last} (pages={self.pages})")

    @property
    def file_name(self) -> str:
        return self.path.name

    @property
    def header_only(self) -> bool:
        """the API fills only the header; the transcript is extracted.text"""
        return self.extracted is not None
