"""A source after the read-only first pass of the intake (IntakePlanner): hashed, looked up in the
store, inspected, checked against bank statements (or the reason it cannot be taken in), its text
fingerprint, whether it follows another source of this run or an archived document, what its call
would cost - and, during the second pass, the state of its transcription call (IntakeScheduler).

Followers never get a call of their own:
- twin_of: an earlier source of this run with the same bytes - it is "schon im Archiv" once that one
  is stored (the same sha256 is never in flight twice);
- version_main / version_leader: the same local text as an archived document (its main id) or as an
  earlier source of this run - stored as a further version without an API call.
A source with a prepared result (IntakeSource.prepared) needs no call either: needs_transcription,
but neither needs_call nor needs_api."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from ..archive.stored_document import StoredDocument
from ..notfiled.not_filed_reason import NotFiledReason
from ..transcription.transcription_result import TranscriptionResult
from .file_inspection import FileInspection
from .paper_shape import PaperShape
from .intake_file_result import IntakeFileResult
from .intake_source import IntakeSource


@dataclass(eq=False)
class PlannedSource:
    # call states (IntakeScheduler)
    NO_CALL, QUEUED, IN_FLIGHT, DONE, BUDGET, NOT_TRIED, REFUSED = (
        "no_call", "queued", "in_flight", "done", "budget", "not_tried", "refused")

    source: IntakeSource
    result: IntakeFileResult
    index: int = 0
    sha256: str | None = None
    existing: StoredDocument | None = None
    inspection: FileInspection | None = None
    error: str | None = None
    failure: NotFiledReason | None = None      # the class of its failure, set where it failed (FailureReason)
    waiting: bool = False                      # --limit
    fingerprint: str = ""                      # TextFingerprint of the local text ("" = none)
    shape: "PaperShape | None" = None          # pages, text layer, annotations - for the shortcut (PaperShape)
    twin_of: "PlannedSource | None" = None
    version_main: str = ""                     # id of the archived main document with the same text
    version_leader: "PlannedSource | None" = None
    charged_pages: int = 1                     # pages the cost estimate counts
    calls: int = 1                             # API calls of its transcription (page ranges, PageRanges)
    header_chars: int | None = None            # read locally: length of its extracted text (one header-only
                                               # call, CostEstimate.document); None: an ordinary transcription
    call_state: str = NO_CALL
    outcome: TranscriptionResult | None = None
    outcome_error: Exception | None = None
    estimate: Decimal | None = None

    @property
    def is_follower(self) -> bool:
        return self.twin_of is not None or bool(self.version_main) or self.version_leader is not None

    @property
    def needs_transcription(self) -> bool:
        """a document that would be stored new (also a version: stored without an API call)"""
        return self.error is None and self.existing is None and not self.waiting

    @property
    def is_prepared(self) -> bool:
        """brings its own transcription result (IntakeSource.prepared)"""
        return self.source.prepared is not None

    @property
    def needs_call(self) -> bool:
        """a transcription call of its own (API or local)"""
        return self.needs_transcription and not self.is_follower and not self.is_prepared

    @property
    def needs_api(self) -> bool:
        return self.needs_call and not self.source.local

    @property
    def header_only(self) -> bool:
        return self.header_chars is not None

    def estimated(self, estimate) -> Decimal:
        """its estimate (CostEstimate.document) - preview, run and budget ask the same"""
        return estimate.document(self.charged_pages, self.calls, self.header_chars)

    @property
    def name(self) -> str:
        return self.source.path.name
