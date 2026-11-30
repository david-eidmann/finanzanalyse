"""'dubletten suchen': a document archived before the textabdruck existed (or taken over without one)
gets it from its original's local text layer (LocalTextExtractor, TextFingerprint) - the original is
only read, the fingerprint goes into the sidecar through DocumentStore.rewrite (a hand edit is kept, a
sidecar changed meanwhile is refused). PDF, .txt and the locally read types (xlsx, docx, csv ...:
their extracted text, as the intake fingerprints it) have a text layer; a scan without
one gets no fingerprint (and is read again by the next run - cheap for an image-only PDF). Dry run:
the fingerprints are computed (the matcher uses them) but nothing is written."""
from __future__ import annotations

import logging
from pathlib import PurePosixPath
from typing import Iterable

from ..archive.archive_session import ArchiveSession
from ..archive.archived_document import ArchivedDocument
from ..archive.text_fingerprint import TextFingerprint
from ..transcription.document_media_type import DocumentMediaType
from ..transcription.errors import TranscriptionError
from ..transcription.local_text_extractor import LocalTextExtractor
from .version_report import VersionReport

log = logging.getLogger("finanzanalyse.documents.versions")


class FingerprintBackfill:
    # a locally read type (EXTRACTED: xlsx, docx, csv ...) too - its text is the one the intake fingerprints
    WITH_TEXT_LAYER = (DocumentMediaType.PDF, DocumentMediaType.TEXT, DocumentMediaType.EXTRACTED)

    def __init__(self, session: ArchiveSession, extractor: LocalTextExtractor | None = None):
        self.session = session
        self.extractor = extractor or LocalTextExtractor()

    def run(self, documents: Iterable[ArchivedDocument], dry_run: bool, report: VersionReport) -> dict[str, str]:
        """id -> fingerprint of every document that got one (dry run: would get one)"""
        store = self.session.store
        found: dict[str, str] = {}
        for d in documents:
            suffix = PurePosixPath(d.path).suffix.lower()
            if d.text_fingerprint or DocumentMediaType.BY_EXTENSION.get(suffix) not in self.WITH_TEXT_LAYER:
                continue
            try:
                text, _ = self.extractor.extract(store.path_of(d.path))
            except (TranscriptionError, OSError) as e:      # unreadable, too large for a local reader ...
                report.unreadable.append(f"{d.path}: {e}")
                continue
            fingerprint = TextFingerprint.of(text)
            if not fingerprint:
                continue
            found[d.sha256] = fingerprint
            report.fingerprints.append(d.path)
            if not dry_run:
                stored = store.open(d.path)
                self.session.index_document(store.rewrite(stored, stored.header.replace(textabdruck=fingerprint)))
                log.info("textabdruck back-filled: %s", d.path)
        return found
