"""What the intake knows about a file before any transcription: type, size, pages and the local
text layer - read through DocumentReader. of() raises the named TranscriptionErrors (unsupported
type, unreadable, password-protected, broken, too large for the API - the last only for a file that
would go to the API), so a file is refused before a call is paid for and --dry-run can name the
reason.

locally_unreadable: the local reader could not open this PDF, but it is neither password-protected
nor broken - it may go to the API. Its text is None (nothing about its content was checked locally:
no bank content check, no text fingerprint), pages is the second reader's count or None (unknown).

extracted: a file of a locally read type (DocumentMediaType.EXTRACTED: docx, xlsx, csv, html ...) -
what its local reader got out of it (local_text is its text, pages None). Such a file goes to the
API only as ONE header-only call on that text (header_only), never as bytes; the bank rule checks
its tables. extension: the file's extension ('.xlsx') - the kind of such a file.

no_transcript: why there is no local transcript (NoTranscript: a scan, an image, a PDF the local reader
cannot open; "" = there is one). unopened() describes a file the local readers refuse (password,
broken) for a local store only: such a file is archived without text, never sent."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..filetypes.file_types import FileTypes
from ..localtext.extracted_text import ExtractedText
from ..transcription.document_limits import DocumentLimits
from ..transcription.document_media_type import DocumentMediaType
from ..transcription.document_reader import DocumentReader
from ..transcription.local_text_extractor import LocalTextExtractor
from ..transcription.no_transcript import NoTranscript


@dataclass(frozen=True)
class FileInspection:
    media_type: str
    size_bytes: int
    pages: int | None
    local_text: str | None
    locally_unreadable: bool = False
    extracted: ExtractedText | None = None
    extension: str = ""
    no_transcript: str = ""

    @classmethod
    def of(cls, path: Path, api: bool, reader: DocumentReader | None = None) -> "FileInspection":
        path = Path(path)
        media_type = DocumentMediaType.of(path)
        reading = (reader or DocumentReader()).read(path)
        if api:
            DocumentLimits.check(path, media_type, reading.pages)
        why = "" if reading.extracted is not None else NoTranscript.of_reading(media_type, reading.text,
                                                                              reading.locally_unreadable)
        return cls(media_type, path.stat().st_size, reading.pages, reading.text, reading.locally_unreadable,
                   reading.extracted, FileTypes.of(path).extension, why)

    @classmethod
    def unopened(cls, path: Path, error: Exception) -> "FileInspection":
        """a file the local readers refused (error: password-protected, broken, unreadable) - only for a
        local store, which archives it without a transcript (never for the API)"""
        path = Path(path)
        return cls(DocumentMediaType.of(path), path.stat().st_size, None, None,
                   extension=FileTypes.of(path).extension, no_transcript=NoTranscript.of_error(error))

    @property
    def header_only(self) -> bool:
        """read locally: the transcript is the extracted text, the API only fills the header"""
        return self.extracted is not None

    @property
    def pages_without_text(self) -> int:
        """pages without a text layer (a scan, a photo, an image page in a PDF, a PDF the local reader
        cannot open): what the local checks (bank statement, same text) cannot read. A .txt and a
        locally read file have none; an image is one such page."""
        if self.media_type == DocumentMediaType.TEXT or DocumentMediaType.is_extracted(self.media_type):
            return 0
        if self.local_text is None:
            return max(1, self.pages or 1)
        return self.local_text.count(LocalTextExtractor.EMPTY_PAGE)

    @property
    def kind(self) -> str:
        """short type for the output ('pdf', 'jpg', ...; a locally read file: its extension, 'xlsx')"""
        if DocumentMediaType.is_extracted(self.media_type):
            return self.extension.lstrip(".")
        return {DocumentMediaType.PDF: "pdf", DocumentMediaType.JPEG: "jpg", DocumentMediaType.PNG: "png",
                DocumentMediaType.TEXT: "txt"}.get(self.media_type, self.media_type)
