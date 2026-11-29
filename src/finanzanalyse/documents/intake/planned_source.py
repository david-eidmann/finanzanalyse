"""A source after the read-only first pass of the intake: hashed, looked up in the store, inspected
(or the reason it cannot be taken in), and whether it waits for a later run (--limit)."""
from __future__ import annotations

from dataclasses import dataclass

from ..archive.stored_document import StoredDocument
from .file_inspection import FileInspection
from .intake_file_result import IntakeFileResult
from .intake_source import IntakeSource


@dataclass
class PlannedSource:
    source: IntakeSource
    result: IntakeFileResult
    sha256: str | None = None
    existing: StoredDocument | None = None
    inspection: FileInspection | None = None
    error: str | None = None
    waiting: bool = False

    @property
    def needs_transcription(self) -> bool:
        return self.error is None and self.existing is None and not self.waiting

    @property
    def needs_api(self) -> bool:
        return self.needs_transcription and not self.source.local
