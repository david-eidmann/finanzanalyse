"""The second (writing) pass of the intake for one planned source - see Intake. Every expected
failure (FinanzError, a file error, a DB error) becomes a named FAILED result; the source is only
ever deleted by SourceRelease after the stored copy was verified."""
from __future__ import annotations

import logging
import sqlite3

from ...core.errors import FinanzError
from ..archive.archive_session import ArchiveSession
from ..archive.sidecar import Sidecar
from ..archive.stored_document import StoredDocument
from ..transcription.model_catalog import ModelCatalog
from ..transcription.transcription_request import TranscriptionRequest
from .akte_matcher import AkteMatcher
from .header_builder import HeaderBuilder
from .intake_error import IntakeError
from .intake_file_result import IntakeFileResult
from .planned_source import PlannedSource
from .source_release import SourceRelease

log = logging.getLogger("finanzanalyse.documents.intake")


class IntakeStep:
    def __init__(self, intake, session: ArchiveSession, builder: HeaderBuilder, matcher: AkteMatcher,
                 known_tags: tuple[tuple[str, str], ...]):
        self.intake = intake
        self.session = session
        self.builder = builder
        self.matcher = matcher
        self.known_tags = known_tags
        self.release = SourceRelease(session.repo)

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
        except (FinanzError, OSError, sqlite3.Error) as e:
            r.status, r.reason = IntakeFileResult.FAILED, self.intake.reason(e, p.source.path)
            log.warning("intake failed: %s", r.reason)
        return r

    def _known(self, p: PlannedSource, doc: StoredDocument) -> None:
        r, presets, h = p.result, p.source.presets, doc.header
        akten = self.builder.akten(h.akten, presets.akten)
        tags = self.builder.tags(presets.tags, start=h.tags)
        added = [a for a in akten if a not in h.akten] + [t for t in tags if t not in h.tags]
        if added:
            doc = self.session.store.rewrite(doc, h.replace(akten=akten, tags=tags))
        self.session.refresh()
        r.status, r.stored_path, r.added = IntakeFileResult.KNOWN, doc.index_path, added
        r.title, r.tags, r.akten = doc.header.titel, doc.header.tags, doc.header.akten
        r.source_removed = self.release.release(p.source, doc, p.sha256)

    def _new(self, p: PlannedSource) -> None:
        source, inspection, r = p.source, p.inspection, p.result
        transcriber = self.intake.transcriber(source.local)
        if source.local and transcriber.source != "lokal":
            raise IntakeError(f"{source.path.name}: darf nicht an die API - kein lokaler Transkribierer, "
                              "nichts gesendet")
        request = TranscriptionRequest(source.path, inspection.media_type, self.intake.today, model=None,
                                       local_text=inspection.local_text, pages=inspection.pages,
                                       hints=source.hints, known_tags=self.known_tags)
        result = transcriber.transcribe(request)
        r.model, r.input_tokens, r.output_tokens = result.modell, result.input_tokens, result.output_tokens
        if result.quelle == "api":
            r.cost_usd = ModelCatalog.cost(result.modell, result.input_tokens, result.output_tokens)
        base = self.builder.base(p.sha256, source.original_name, source.local)
        sidecar = self.builder.with_presets(self.builder.transcribed(base, result), source.presets)
        matches = [m for m in self.matcher.match(sidecar.header.referenzen) if m.akte not in sidecar.header.akten]
        if matches:
            akten = self.builder.akten(sidecar.header.akten, [m.akte for m in matches])
            sidecar = Sidecar(sidecar.header.replace(akten=akten), sidecar.text)
        slug = self.builder.slug(result, source.presets, source.original_name)
        doc = self.session.store.add(source.path, sidecar.header, sidecar.text, slug)
        self.session.refresh()
        r.status, r.stored_path = IntakeFileResult.STORED, doc.index_path
        r.title, r.tags, r.akten = doc.header.titel, doc.header.tags, doc.header.akten
        r.matched_akten = [m.text() for m in matches]
        r.source_removed = self.release.release(source, doc, p.sha256)
