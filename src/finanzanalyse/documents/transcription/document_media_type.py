"""File extension -> media type of the files the transcription accepts."""
from __future__ import annotations

from pathlib import Path

from .errors import UnsupportedDocumentError


class DocumentMediaType:
    PDF = "application/pdf"
    JPEG = "image/jpeg"
    PNG = "image/png"
    TEXT = "text/plain"
    BY_EXTENSION = {".pdf": PDF, ".jpg": JPEG, ".jpeg": JPEG, ".png": PNG, ".txt": TEXT}
    IMAGES = (JPEG, PNG)

    @classmethod
    def of(cls, path: Path | str) -> str:
        path = Path(path)
        media_type = cls.BY_EXTENSION.get(path.suffix.lower())
        if media_type is None:
            raise UnsupportedDocumentError(
                f"{path.name}: Dateityp '{path.suffix or '(ohne Endung)'}' wird nicht transkribiert "
                f"- möglich sind {', '.join(sorted(cls.BY_EXTENSION))}")
        return media_type

    @classmethod
    def is_image(cls, media_type: str) -> bool:
        return media_type in cls.IMAGES
