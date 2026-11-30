"""Transcription without any network: the text layer of the file (LocalTextExtractor) and the
caller's hints, nothing guessed beyond them. For files that must never reach the API
(daten/inbox/dokumente/lokal/, --lokal). A scan without a text layer gets an empty transcript.
A request with an extracted text (TranscriptionRequest.extracted; an EXTRACTED file without it is read
by its local reader here) stores that text with the reader's notes in front (LocalTextNotes), no pages."""
from __future__ import annotations

import logging

from ..localtext.local_text_notes import LocalTextNotes
from ..localtext.local_text_readers import LocalTextReaders
from .document_media_type import DocumentMediaType
from .local_text_extractor import LocalTextExtractor
from .transcriber import Transcriber
from .transcription_request import TranscriptionRequest
from .transcription_result import TranscriptionResult

log = logging.getLogger("finanzanalyse.documents.transcription")


class LocalTranscriber(Transcriber):
    def __init__(self, extractor: LocalTextExtractor | None = None):
        self._extractor = extractor or LocalTextExtractor()

    @property
    def source(self) -> str:
        return "lokal"

    @property
    def model(self) -> str:
        return ""

    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        extracted = request.extracted
        if extracted is None and DocumentMediaType.is_extracted(request.media_type):
            extracted = LocalTextReaders.read(request.path)
        if extracted is not None:      # the extracted text with the reader's notes; never an image
            text, pages = LocalTextNotes.body(extracted.notes, extracted.text), None
        else:
            text, pages = self._text_layer(request)
        if not text:
            log.info("%s: no text layer - stored without transcript", request.file_name)
        hints = request.hints
        title = (hints.title or "").strip()
        sender = (hints.sender or "").strip()
        short = " ".join(p for p in (sender, title) if p) or request.path.stem
        return TranscriptionResult(
            text=text or "", datum=hints.date, absender=sender, titel=title, kurzname=short,
            zusammenfassung="", tags=tuple(hints.tags), betrag_cent=None, faellig=None, frist=None,
            frist_text="", handlungsbedarf="", referenzen=(), seiten=pages, quelle=self.source,
            modell="", prompt_version=0, input_tokens=0, output_tokens=0)

    def _text_layer(self, request: TranscriptionRequest) -> tuple[str | None, int | None]:
        text, pages = request.local_text, request.pages
        if text is None or pages is None:
            extracted_text, extracted_pages = self._extractor.extract(request.path)
            text = text if text is not None else extracted_text
            pages = pages if pages is not None else extracted_pages
        return text, pages
