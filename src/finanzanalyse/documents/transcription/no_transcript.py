"""Why a document stored locally (--lokal, inbox/dokumente/lokal/) has no transcript: a scan without a
text layer, an image, a PDF the local reader cannot open, a password-protected or broken file. Such a
file is archived anyway - original unchanged, provenance complete, findable by name, provenance, tags
and Akte - and never goes to the API on its own; 'dokumente transkribieren --api-erlauben' can fill the
text in later when Gunnar releases it.

The mark is [transkription] modell = "ohne Abschrift: <why>" in the sidecar (quelle stays "lokal" - the
index allows only 'api' and 'lokal' there), so the index column transcription_model carries it:
'transcription_model LIKE "ohne Abschrift:%"' lists them, no new column. A re-transcription writes its
model there and the mark is gone."""
from __future__ import annotations

from .document_media_type import DocumentMediaType
from .errors import PasswordProtectedDocumentError
from .local_text_extractor import LocalTextExtractor
from .page_markers import PageMarkers


class NoTranscript:
    PREFIX = "ohne Abschrift"
    SCAN = "Scan ohne Textschicht"
    IMAGE = "Bild"
    UNREADABLE = "PDF lokal nicht lesbar"
    PASSWORD = "passwortgeschützt"
    BROKEN = "nicht lesbar oder beschädigt"
    NOT_OPENED = (UNREADABLE, PASSWORD, BROKEN)     # the local reader is not asked again for these

    @classmethod
    def marker(cls, why: str) -> str:
        return f"{cls.PREFIX}: {why}"

    @classmethod
    def is_marker(cls, model: str) -> bool:
        return model.startswith(f"{cls.PREFIX}:")

    @classmethod
    def of_reading(cls, media_type: str, text: str | None, locally_unreadable: bool) -> str:
        """why a file the local reader has read has no transcript; "" when it has one (a text, a locally
        read type, a .txt - even an empty one: its content is all there is)"""
        if locally_unreadable:
            return cls.UNREADABLE
        if DocumentMediaType.is_image(media_type):
            return cls.IMAGE
        if media_type != DocumentMediaType.PDF:
            return ""
        return "" if cls.has_text(text) else cls.SCAN

    @classmethod
    def of_error(cls, error: Exception) -> str:
        """why a file the local readers refused has no transcript"""
        return cls.PASSWORD if isinstance(error, PasswordProtectedDocumentError) else cls.BROKEN

    @staticmethod
    def has_text(text: str | None) -> bool:
        """any word besides the page markers and the placeholders of empty pages"""
        if not text:
            return False
        return bool(PageMarkers.PATTERN.sub("", text).replace(LocalTextExtractor.EMPTY_PAGE, "").strip())
