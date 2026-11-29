"""The second (writing) pass of the intake for one planned source - see Intake. Runs on the main
thread only, one file at a time (IntakeScheduler): the transcription call of the file was made on a
worker thread before and is handed in as PlannedSource.outcome / outcome_error.

Every failure becomes a named FAILED result (an unexpected exception with its type and message, the
traceback in the log); the source is only ever deleted by SourceRelease after the stored copy was
verified.

Cost: a successful call and a call whose answer was not used (TranscriptionError.usage) both
count in the file's tokens and cost.

A source whose content is already archived is never transcribed again. Only explicit presets
(--akte, --tag of this command) and its place of discovery (provenance, unless the same place is
recorded already) are merged into its sidecar; the takeover changes an existing sidecar never - a
rerun of 'dokumente uebernehmen' must not undo what Gunnar has corrected since. The same file in two
Akten folders: the document stored new in this run gets the Akten of all its takeover twins of this
run (takeover_akten), so the second Akte is not lost, while a later run still adds nothing to a
document stored before.

A version follower (same local text as an archived document or an earlier source of this run) is
stored without an API call as a further version of the main (HeaderBuilder.version); when that
main of this run was not stored (failed, budget, limit), the follower waits. A twin (same bytes)
whose leader was not stored waits as well."""
from __future__ import annotations

import logging

from ..archive.archive_session import ArchiveSession
from ..archive.sidecar import Sidecar
from ..archive.stored_document import StoredDocument
from ..transcription.errors import TranscriptionError, TranscriptionTruncatedError
from ..transcription.transcriber import Transcriber
from ..transcription.transcription_request import TranscriptionRequest
from ..transcription.transcription_usage import TranscriptionUsage
from .akte_matcher import AkteMatcher
from .bank_statement_error import BankStatementError
from .header_builder import HeaderBuilder
from .intake_error import IntakeError
from .intake_file_result import IntakeFileResult
from .intake_presets import IntakePresets
from .intake_source import IntakeSource
from .planned_source import PlannedSource
from .source_release import SourceRelease

log = logging.getLogger("finanzanalyse.documents.intake")


class IntakeStep:
    PROVENANCE_ADDED = "Herkunft"

    def __init__(self, intake, session: ArchiveSession, builder: HeaderBuilder, matcher: AkteMatcher,
                 known_tags: tuple[tuple[str, str], ...], takeover_akten: dict[str, tuple[str, ...]] | None = None):
        self.intake = intake
        self.session = session
        self.builder = builder
        self.matcher = matcher
        self.known_tags = known_tags
        self.takeover_akten = takeover_akten or {}
        self.release = SourceRelease(session.repo, intake.location)

    # --- before the call (main thread) ---------------------------------------------------------------
    def prepare(self, p: PlannedSource) -> tuple[TranscriptionRequest, Transcriber]:
        """the request and the transcriber of a source that needs a call - through the last gate"""
        source, inspection = p.source, p.inspection
        transcriber = self.intake.transcriber_for(source, inspection.local_text)
        request = self._request(p)
        return request, transcriber

    def _request(self, p: PlannedSource) -> TranscriptionRequest:
        inspection = p.inspection
        return TranscriptionRequest(p.source.path, inspection.media_type, self.intake.today, model=None,
                                    local_text=inspection.local_text, pages=inspection.pages,
                                    hints=p.source.hints, known_tags=self.known_tags)

    # --- after the call (main thread) ----------------------------------------------------------------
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
            elif p.twin_of is not None:
                self.wait_for(p, p.twin_of, "gleicher Inhalt")
            elif p.version_main or p.version_leader is not None:
                self._version(p)
            else:
                self._new(p)
        except Exception as e:      # noqa: BLE001 - named per file, traceback in the log (Intake.failure)
            if isinstance(e, TranscriptionError) and e.usage is not None:
                self._charge(r, e.usage)
            if isinstance(e, TranscriptionTruncatedError) and not p.source.local:     # paid once, never again
                self._remember_truncated(p, e)
            r.status, r.reason = IntakeFileResult.FAILED, self.intake.failure(e, p.source.path)
        return r

    @staticmethod
    def skip(p: PlannedSource) -> IntakeFileResult:
        """a source not tried because the run was stopped: it stays where it is"""
        r = p.result
        r.status, r.reason = IntakeFileResult.FAILED, "nicht versucht - der Lauf wurde abgebrochen (siehe unten)"
        return r

    @staticmethod
    def wait_budget(p: PlannedSource) -> IntakeFileResult:
        r = p.result
        r.status, r.wait_reason = IntakeFileResult.WAITING, IntakeFileResult.WAIT_BUDGET
        return r

    @staticmethod
    def wait_for(p: PlannedSource, leader: PlannedSource, what: str) -> IntakeFileResult:
        r = p.result
        r.status, r.wait_reason = IntakeFileResult.WAITING, IntakeFileResult.WAIT_LEADER
        r.note = f"wartet auf {leader.name} ({what}, nicht abgelegt)"
        return r

    def fail(self, p: PlannedSource, error: Exception) -> IntakeFileResult:
        r = p.result
        r.status, r.reason = IntakeFileResult.FAILED, self.intake.failure(error, p.source.path)
        r.bank_refused = r.bank_refused or isinstance(error, BankStatementError)
        return r

    # --- the cases -----------------------------------------------------------------------------------
    def _known(self, p: PlannedSource, doc: StoredDocument) -> None:
        r, presets, h = p.result, p.source.presets, doc.header
        added: list[str] = []
        header = h
        if p.source.origin != IntakeSource.AKTE:
            akten = self.builder.akten(h.akten, presets.akten)
            tags = self.builder.tags(presets.tags, start=h.tags)
            added = [a for a in akten if a not in h.akten] + [t for t in tags if t not in h.tags]
            if added:
                header = h.replace(akten=akten, tags=tags)
            if p.source.provenance is not None:
                with_place = header.with_provenance(p.source.provenance)
                if with_place is not header:
                    header = with_place
                    added.append(self.PROVENANCE_ADDED)
        if header is not h:
            doc = self.session.store.rewrite(doc, header)
        self.session.index_document(doc)
        r.status, r.stored_path, r.added = IntakeFileResult.KNOWN, doc.index_path, added
        r.title, r.tags, r.akten = doc.header.titel, doc.header.tags, doc.header.akten
        r.source_removed = self.release.release(p.source, doc, p.sha256)

    def _new(self, p: PlannedSource) -> None:
        source, r = p.source, p.result
        if p.outcome_error is not None:
            raise p.outcome_error
        result = p.outcome
        if result is None:
            raise IntakeError(f"{source.path.name}: keine Abschrift erhalten - nichts gespeichert")
        if result.quelle == "api":
            self._charge(r, result.usage)
        base = self.builder.base(p.sha256, source.original_name, source.local, source.provenance, p.fingerprint)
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

    def _version(self, p: PlannedSource) -> None:
        source, r = p.source, p.result
        main_id = p.version_main
        if not main_id:
            leader = p.version_leader
            if leader.result.status != IntakeFileResult.STORED:
                self.wait_for(p, leader, "gleicher Text")
                return
            main_id = leader.result.version_of or leader.result.sha256
        main = self._main(main_id, source.path.name)
        result = self.intake.transcriber(local=True).transcribe(self._request(p))
        base = self.builder.base(p.sha256, source.original_name, source.local, source.provenance, p.fingerprint)
        sidecar = self.builder.with_presets(self.builder.version(base, main.header, result), source.presets)
        slug = self.builder.slug_of(source.presets.titel, main.header.titel, source.original_name.rsplit(".", 1)[0])
        doc = self.session.store.add(source.path, sidecar.header, sidecar.text, slug)
        self.session.index_document(doc)
        r.status, r.stored_path, r.version_of = IntakeFileResult.STORED, doc.index_path, main.sha256
        r.title, r.tags, r.akten = doc.header.titel, doc.header.tags, doc.header.akten
        r.source_removed = self.release.release(source, doc, p.sha256)

    def _main(self, main_id: str, name: str) -> StoredDocument:
        """the main document in the store; a main that is itself a version leads to its main (flat)"""
        main = self.session.store.find(main_id)
        if main is not None and main.header.fassung_von:
            main = self.session.store.find(main.header.fassung_von)
        if main is None:
            raise IntakeError(f"{name}: gleicher Text wie Dokument {main_id[:8]}, das aber nicht im Archiv liegt - "
                              "'finanz dokumente reindex' prüfen")
        return main

    def _remember_truncated(self, p: PlannedSource, error: TranscriptionTruncatedError) -> None:
        try:
            self.intake.truncated.record(p.sha256, error.max_tokens or self.intake.output_tokens_limit, error.usage,
                                         self.intake.today)
        except Exception as e:      # noqa: BLE001 - the file's own failure is the one to report
            log.error("%s: truncated call not remembered", p.name, exc_info=e)

    @staticmethod
    def _charge(r: IntakeFileResult, usage: TranscriptionUsage) -> None:
        r.model, r.input_tokens, r.output_tokens = usage.model, usage.input_tokens, usage.output_tokens
        r.cost_usd = usage.cost()
