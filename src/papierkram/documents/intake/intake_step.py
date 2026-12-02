"""The second (writing) pass of the intake for one planned source - see Intake. Runs on the main
thread only, one file at a time (IntakeScheduler): the transcription call of the file was made on a
worker thread before and is handed in as PlannedSource.outcome / outcome_error.

Every failure becomes a named FAILED result (an unexpected exception with its type and message, the
traceback in the log); the source is only ever deleted by SourceRelease after the stored copy was
verified.

Cost: a successful call and a call whose answer was not used (TranscriptionError.usage) both
count in the file's tokens and cost. Every failure after a paid call - an error that carries usage
(refused, cut off, unreadable or incomplete answer, a stop between page ranges), or a good paid answer
whose storing failed - is remembered at once for its content (PaidFailures; never for a lokal
source): the next run does not send it again without --nochmal. A failure to remember it is named in
the file's reason, never instead of the file's own failure.

A source whose content is already archived is never transcribed again. Only explicit presets
(--akte, --tag of this command) and its place of discovery (provenance, unless the same place is
recorded already) are merged into its sidecar; the takeover changes an existing sidecar never - a
rerun of 'dokumente uebernehmen' must not undo what Gunnar has corrected since. The same file in two
Akten folders: the document stored new in this run gets the Akten of all its takeover twins of this
run (takeover_akten), so the second Akte is not lost, while a later run still adds nothing to a
document stored before.

A source with a prepared result (IntakeSource.prepared) is stored like a transcribed one from that
result, without a call; its cost was paid and recorded by whoever made it (the sidecar holds it,
transkription.kosten_usd) - the run's report does not charge it again, and a failure to store it
is no paid failure of this run.

A version follower (same local text as an archived document or an earlier source of this run) is
stored without an API call as a further version of the main (HeaderBuilder.version); when that
main of this run was not stored (failed, budget, limit), the follower waits. A twin (same bytes)
whose leader was not stored waits as well."""
from __future__ import annotations

import logging

from ..archive.archive_session import ArchiveSession
from ..archive.sidecar import Sidecar
from ..archive.stored_document import StoredDocument
from ..notfiled.paid_failure import PaidFailure
from ..transcription.errors import TranscriptionTruncatedError
from ..transcription.ranged_transcriber import Gate
from ..transcription.transcriber import Transcriber
from ..transcription.transcription_request import TranscriptionRequest
from ..transcription.transcription_usage import TranscriptionUsage
from .akte_matcher import AkteMatcher
from .bank_statement_error import BankStatementError
from .failure_reason import FailureReason
from .header_builder import HeaderBuilder
from .intake_error import IntakeError
from .intake_file_result import IntakeFileResult
from .intake_presets import IntakePresets
from .intake_source import IntakeSource
from .planned_source import PlannedSource
from .source_release import SourceRelease

log = logging.getLogger("papierkram.documents.intake")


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
    def prepare(self, p: PlannedSource, gate: Gate | None = None) -> tuple[TranscriptionRequest, Transcriber]:
        """the request and the transcriber of a source that needs a call - through the last gate;
        gate: asked between the calls of a document in page ranges (RunBudget.gate)"""
        request = self._request(p)      # the gate checks exactly what is sent
        transcriber = self.intake.transcriber_for(p.source, request, gate=gate)
        return request, transcriber

    def _request(self, p: PlannedSource) -> TranscriptionRequest:
        """extracted: a locally read file - one header-only call on its text (never its bytes)"""
        inspection = p.inspection
        return TranscriptionRequest(p.source.path, inspection.media_type, self.intake.today, model=None,
                                    local_text=inspection.local_text, pages=inspection.pages,
                                    hints=p.source.hints, known_tags=self.known_tags,
                                    local_unreadable=inspection.locally_unreadable,
                                    extracted=inspection.extracted,
                                    no_transcript=inspection.no_transcript if p.source.local else "",
                                    classification=self.session.classification)

    # --- after the call (main thread) ----------------------------------------------------------------
    def process(self, p: PlannedSource) -> IntakeFileResult:
        r = p.result
        if p.waiting:
            return r
        if p.error is not None:     # no paper (left out on purpose) is not a failure
            r.status = IntakeFileResult.LEFT_OUT if r.left_out else IntakeFileResult.FAILED
            r.reason = p.error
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
            usage = self._usage_of(e)
            if usage is not None:
                self._charge(r, usage)
            r.status, r.reason = IntakeFileResult.FAILED, self.intake.failure(e, p.source.path)
            paid = usage or self._paid_answer(p)
            p.failure = FailureReason.of(e, paid=paid is not None)
            if paid is not None and not p.source.local:     # paid once: not sent again without --nochmal
                self._remember_paid(p, e, paid)
        return r

    @staticmethod
    def skip(p: PlannedSource) -> IntakeFileResult:
        """a source not tried because the run was stopped: it stays where it is"""
        r = p.result
        r.status, r.reason = IntakeFileResult.FAILED, "nicht versucht - der Lauf wurde abgebrochen (siehe unten)"
        p.failure = FailureReason.NOT_TRIED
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
        p.failure = FailureReason.of(error)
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
            with_place = self._with_places(header, p.source.provenances)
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
        result = source.prepared if p.is_prepared else p.outcome
        if result is None:
            raise IntakeError(f"{source.path.name}: keine Abschrift erhalten - nichts gespeichert")
        if result.quelle == "api" and not p.is_prepared:
            self._charge(r, result.usage)
        r.pseudonymised = result.pseudonymised
        r.pseudonym_unsent = result.pseudonym_unsent
        base = self._with_places(self.builder.base(p.sha256, source.original_name, source.local, source.provenance,
                                                   p.fingerprint), source.more_provenance)
        sidecar = self.builder.with_presets(self.builder.transcribed(base, result), source.presets)
        if p.sha256 in self.takeover_akten:
            sidecar = self.builder.with_presets(sidecar, IntakePresets(akten=self.takeover_akten[p.sha256]))
        matches = [m for m in self.matcher.match(sidecar.header.referenzen) if m.akte not in sidecar.header.akten]
        if matches:
            akten = self.builder.akten(sidecar.header.akten, [m.akte for m in matches])
            sidecar = Sidecar(sidecar.header.replace(akten=akten), sidecar.text)
        if r.bank_released and result.quelle == "api":
            sidecar = Sidecar(self.builder.bank_released(sidecar.header), sidecar.text)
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
        base = self._with_places(self.builder.base(p.sha256, source.original_name, source.local, source.provenance,
                                                   p.fingerprint), source.more_provenance)
        sidecar = self.builder.with_presets(self.builder.version(base, main.header, result), source.presets)
        slug = self.builder.slug_of(source.presets.titel, main.header.titel, source.original_name.rsplit(".", 1)[0])
        doc = self.session.store.add(source.path, sidecar.header, sidecar.text, slug)
        self.session.index_document(doc)
        r.status, r.stored_path, r.version_of = IntakeFileResult.STORED, doc.index_path, main.sha256
        r.title, r.tags, r.akten = doc.header.titel, doc.header.tags, doc.header.akten
        r.source_removed = self.release.release(source, doc, p.sha256)

    @staticmethod
    def _with_places(header, provenances):
        """header with every provenance appended that names a new place (the same object when none does)"""
        for provenance in provenances:
            header = header.with_provenance(provenance)
        return header

    def _main(self, main_id: str, name: str) -> StoredDocument:
        """the main document in the store; a main that is itself a version leads to its main (flat)"""
        main = self.session.store.find(main_id)
        if main is not None and main.header.fassung_von:
            main = self.session.store.find(main.header.fassung_von)
        if main is None:
            raise IntakeError(f"{name}: gleicher Text wie Dokument {main_id[:8]}, das aber nicht im Archiv liegt - "
                              "'papierkram dokumente reindex' prüfen")
        return main

    @staticmethod
    def _usage_of(error: Exception) -> TranscriptionUsage | None:
        """the tokens of the paid call(s) an error carries (TranscriptionError.usage), else None"""
        usage = getattr(error, "usage", None)
        return usage if isinstance(usage, TranscriptionUsage) else None

    def _paid_answer(self, p: PlannedSource) -> TranscriptionUsage | None:
        """the usage of a good API answer of this source whose content is not in the archive after the
        failure (storing failed) - None when no API answer came or the document is archived (a failure
        after storing, e.g. releasing the source, cost nothing that is lost)"""
        result = p.outcome
        if result is None or p.outcome_error is not None or result.quelle != "api":
            return None
        try:
            archived = self.session.store.find(p.sha256) is not None
        except Exception as e:      # noqa: BLE001 - unknown: remember the payment rather than lose it
            log.warning("%s: archive not checked after a failure (%s)", p.name, e)
            archived = False
        return None if archived else result.usage

    def _remember_paid(self, p: PlannedSource, error: Exception, usage: TranscriptionUsage) -> None:
        r = p.result
        prefix = f"{p.name}: "
        reason_text = r.reason[len(prefix):] if r.reason.startswith(prefix) else r.reason
        limit = error.max_tokens if isinstance(error, TranscriptionTruncatedError) else None
        try:
            self.intake.paid_failures.record(p.sha256, PaidFailure.reason_of(error), reason_text,
                                             limit or self.intake.call_limit(p.header_only), usage,
                                             self.intake.today,
                                             calls=usage.calls)
        except Exception as e:      # noqa: BLE001 - the file's own failure stays the one reported
            log.error("%s: paid failure not remembered", p.name, exc_info=e)
            r.reason += (f" - ACHTUNG: die Kosten dieses Aufrufs sind nicht vermerkt ({type(e).__name__}: {e}); "
                         "ein nächster Lauf würde die Datei erneut senden und bezahlen")

    @staticmethod
    def _charge(r: IntakeFileResult, usage: TranscriptionUsage) -> None:
        r.model, r.input_tokens, r.output_tokens = usage.model, usage.input_tokens, usage.output_tokens
        r.cost_usd = usage.cost()
