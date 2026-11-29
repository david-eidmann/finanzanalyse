"""The second (writing) pass of the intake for one planned source - see Intake. Every failure
becomes a named FAILED result (an unexpected exception with its type and message, the traceback in
the log); the source is only ever deleted by SourceRelease after the stored copy was verified.

A refused key (401/403, ApiAuthenticationError) stops the run: the files stored so far stay stored,
the rest is not tried and stays where it is (Intake.run, IntakeReport.aborted).

Cost: a successful call and a call whose answer was not used (TranscriptionError.usage) both
count in the file's tokens and cost.

A source whose content is already archived is never transcribed again. Only explicit presets
(--akte, --tag of this command) are merged into its sidecar; the takeover's presets (derived from
the old folder) never are - a rerun of 'dokumente uebernehmen' must not undo what Gunnar has
corrected since. The same file in two Akten folders: the document stored new in this run gets the
Akten of all its takeover twins of this run (takeover_akten), so the second Akte is not lost, while a
later run still adds nothing to a document stored before."""
from __future__ import annotations

import logging

from ..archive.archive_session import ArchiveSession
from ..archive.sidecar import Sidecar
from ..archive.stored_document import StoredDocument
from ..transcription.errors import ApiAuthenticationError, TranscriptionError
from ..transcription.transcription_request import TranscriptionRequest
from ..transcription.transcription_usage import TranscriptionUsage
from .akte_matcher import AkteMatcher
from .header_builder import HeaderBuilder
from .intake_file_result import IntakeFileResult
from .intake_presets import IntakePresets
from .intake_source import IntakeSource
from .planned_source import PlannedSource
from .source_release import SourceRelease

log = logging.getLogger("finanzanalyse.documents.intake")


class IntakeStep:
    def __init__(self, intake, session: ArchiveSession, builder: HeaderBuilder, matcher: AkteMatcher,
                 known_tags: tuple[tuple[str, str], ...], takeover_akten: dict[str, tuple[str, ...]] | None = None):
        self.intake = intake
        self.session = session
        self.builder = builder
        self.matcher = matcher
        self.known_tags = known_tags
        self.takeover_akten = takeover_akten or {}
        self.release = SourceRelease(session.repo)
        self.abort_reason: str | None = None       # set by a refused key: the run stops after this file

    def process(self, p: PlannedSource) -> IntakeFileResult:
        r = p.result
        if p.waiting:
            return r
        if p.error is not None:
            r.status, r.reason = IntakeFileResult.FAILED, p.error
            return r
        try:
            existing = self.session.store.find(p.sha256)      # also a twin stored earlier in this run
            if existing is not None:
                self._known(p, existing)
            else:
                self._new(p)
        except Exception as e:      # noqa: BLE001 - named per file, traceback in the log (Intake.failure)
            if isinstance(e, TranscriptionError) and e.usage is not None:
                self._charge(r, e.usage)
            r.status, r.reason = IntakeFileResult.FAILED, self.intake.failure(e, p.source.path)
            if isinstance(e, ApiAuthenticationError):
                self.abort_reason = r.reason
        return r

    @staticmethod
    def skip(p: PlannedSource) -> IntakeFileResult:
        """a source not tried because the run was stopped: it stays where it is"""
        r = p.result
        r.status, r.reason = IntakeFileResult.FAILED, "nicht versucht - der Lauf wurde abgebrochen (siehe unten)"
        return r

    def _known(self, p: PlannedSource, doc: StoredDocument) -> None:
        r, presets, h = p.result, p.source.presets, doc.header
        added = []
        if p.source.origin != IntakeSource.AKTE:
            akten = self.builder.akten(h.akten, presets.akten)
            tags = self.builder.tags(presets.tags, start=h.tags)
            added = [a for a in akten if a not in h.akten] + [t for t in tags if t not in h.tags]
        if added:
            doc = self.session.store.rewrite(doc, h.replace(akten=akten, tags=tags))
        self.session.index_document(doc)
        r.status, r.stored_path, r.added = IntakeFileResult.KNOWN, doc.index_path, added
        r.title, r.tags, r.akten = doc.header.titel, doc.header.tags, doc.header.akten
        r.source_removed = self.release.release(p.source, doc, p.sha256)

    def _new(self, p: PlannedSource) -> None:
        source, inspection, r = p.source, p.inspection, p.result
        transcriber = self.intake.transcriber_for(source)
        request = TranscriptionRequest(source.path, inspection.media_type, self.intake.today, model=None,
                                       local_text=inspection.local_text, pages=inspection.pages,
                                       hints=source.hints, known_tags=self.known_tags)
        result = transcriber.transcribe(request)
        if result.quelle == "api":
            self._charge(r, result.usage)
        base = self.builder.base(p.sha256, source.original_name, source.local)
        sidecar = self.builder.with_presets(self.builder.transcribed(base, result), source.presets)
        if p.sha256 in self.takeover_akten:
            sidecar = self.builder.with_presets(sidecar, IntakePresets(akten=self.takeover_akten[p.sha256]))
        matches = [m for m in self.matcher.match(sidecar.header.referenzen) if m.akte not in sidecar.header.akten]
        if matches:
            akten = self.builder.akten(sidecar.header.akten, [m.akte for m in matches])
            sidecar = Sidecar(sidecar.header.replace(akten=akten), sidecar.text)
        slug = self.builder.slug(result, source.presets, source.original_name)
        doc = self.session.store.add(source.path, sidecar.header, sidecar.text, slug)
        self.session.index_document(doc)
        r.status, r.stored_path = IntakeFileResult.STORED, doc.index_path
        r.title, r.tags, r.akten = doc.header.titel, doc.header.tags, doc.header.akten
        r.matched_akten = [m.text() for m in matches]
        r.source_removed = self.release.release(source, doc, p.sha256)

    @staticmethod
    def _charge(r: IntakeFileResult, usage: TranscriptionUsage) -> None:
        r.model, r.input_tokens, r.output_tokens = usage.model, usage.input_tokens, usage.output_tokens
        r.cost_usd = usage.cost()
