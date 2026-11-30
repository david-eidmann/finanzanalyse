"""File extension -> media type of a file that can become a document, derived from the one table of
file types (FileTypes) - no list of extensions of its own.

A TRANSCRIBED type (PDF, JPG/PNG, .txt) keeps the media type the API is told; every LOCAL_TEXT type
(docx, xlsx, csv, html, ...) is EXTRACTED: its text comes from a local reader (LocalTextReaders) and
its bytes are never sent - only the extracted text goes into a header-only call. of() refuses every
other type with the table's sentence (FileType.refusal): NotPaperworkError for a type left out on
purpose (LEFT_OUT), UnsupportedDocumentError for a container (ARCHIVE) or an unsupported type.
BY_EXTENSION: every document extension -> its media type (EXTRACTED for the local ones)."""
from __future__ import annotations

from pathlib import Path

from ..filetypes.file_category import FileCategory
from ..filetypes.file_types import FileTypes
from .errors import NotPaperworkError, UnsupportedDocumentError


_EXTRACTED = "text/x-extracted"


class DocumentMediaType:
    PDF = FileTypes.BY_EXTENSION[".pdf"].media_type
    JPEG = FileTypes.BY_EXTENSION[".jpg"].media_type
    PNG = FileTypes.BY_EXTENSION[".png"].media_type
    TEXT = FileTypes.BY_EXTENSION[".txt"].media_type
    EXTRACTED = _EXTRACTED              # text read locally (LOCAL_TEXT); the file itself is never sent
    BY_EXTENSION: dict[str, str] = {
        row.extension: row.media_type if row.category == FileCategory.TRANSCRIBED else _EXTRACTED
        for row in FileTypes.ROWS if row.is_document}
    IMAGES = tuple(dict.fromkeys(row.media_type for row in FileTypes.ROWS
                                 if row.category == FileCategory.TRANSCRIBED and row.is_image))

    @classmethod
    def of(cls, path: Path | str) -> str:
        path = Path(path)
        row = FileTypes.of(path)
        if row.is_document:
            return cls.BY_EXTENSION[row.extension]
        if row.category == FileCategory.LEFT_OUT:
            raise NotPaperworkError(row.refusal(path.name))
        raise UnsupportedDocumentError(row.refusal(path.name))

    @classmethod
    def is_image(cls, media_type: str) -> bool:
        return media_type in cls.IMAGES

    @classmethod
    def is_extracted(cls, media_type: str) -> bool:
        return media_type == cls.EXTRACTED
