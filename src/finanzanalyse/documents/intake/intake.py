"""The intake pipeline - the one way a document gets into the archive (design_wave2 'C1').

First pass, read-only, per source: hash -> already in the store? -> type, size, pages, text layer
(FileInspection; API limits only for files that go to the API) -> --limit. A missing API key aborts
after this pass, before the first file is touched, when any file needs the API. --dry-run stops
after this pass.

Second pass (IntakeStep), per source; a failure is named, the source stays where it is, the run
goes on - also an unexpected exception (its type and message in the report, the traceback in the
log), so one damaged file never blocks the rest of the inbox. Only a refused key (401/403) stops the
run: what is stored stays stored, the rest is not tried (IntakeReport.aborted):
- already in the store: no transcription; explicit presets (--akte, --tag) are merged into its
  sidecar, the takeover's presets never (what Gunnar corrected since stays corrected);
- otherwise: transcribe (transcriber_for: local for lokal sources and for anything below
  inbox/dokumente/lokal/ - checked right before the transcriber is chosen) -> sidecar (model values, fingerprints, then presets and matched Akten on top) ->
  DocumentStore.add (copy, re-hash, sidecar written and read back) -> index refreshed;
- then SourceRelease: a source that leaves its place is deleted only after the stored original
  was re-hashed, the sidecar read back and the index holds the document."""
from __future__ import annotations

import datetime as dt
import logging
import sqlite3
from pathlib import Path

from ...core.errors import FinanzError
from ...core.file_hash import FileHash
from ..archive.archive_session import ArchiveSession
from ..archive.deadline_list import DeadlineList
from ..archive.document_store import DocumentStore
from ..archive.sidecar import Sidecar
from ..archive.sidecar_error import SidecarError
from ..archive.stored_name import StoredName
from ..transcription.errors import ApiKeyMissingError
from ..transcription.model_catalog import ModelCatalog
from ..transcription.transcriber import Transcriber
from ..transcription.transcriber_factory import TranscriberFactory
from .akte_matcher import AkteMatcher
from .file_inspection import FileInspection
from .header_builder import HeaderBuilder
from .intake_error import IntakeError
from .intake_file_result import IntakeFileResult
from .intake_report import IntakeReport
from .intake_source import IntakeSource
from .intake_step import IntakeStep
from .planned_source import PlannedSource
from .source_location import SourceLocation

log = logging.getLogger("finanzanalyse.documents.intake")


class Intake:
    def __init__(self, ctx, model: str | None = None, limit: int | None = None, dry_run: bool = False,
                 quiet: bool = False, today: dt.date | None = None):
        if limit is not None and limit < 0:
            raise IntakeError(f"--limit {limit}: 0 oder mehr erwartet")
        self.ctx = ctx
        self.model = ModelCatalog.check_selectable(model) if model else None
        self.limit = limit
        self.dry_run = dry_run
        self.quiet = quiet
        self.today = today or dt.date.today()
        self.store = DocumentStore(ctx.data_dir)
        self.location = SourceLocation(ctx.data_dir)
        self._transcribers: dict[bool, Transcriber] = {}

    # --- run -----------------------------------------------------------------------------------------
    def run(self, sources: list[IntakeSource], notes: list[str] | None = None) -> IntakeReport:
        report = IntakeReport(dry_run=self.dry_run, notes=list(notes or []))
        planned = [self._plan(s) for s in sources]
        self._apply_limit(planned)
        if self.dry_run:
            report.results = self._dry(planned)
            return report
        session = ArchiveSession(self.ctx, quiet=self.quiet)
        if any(p.needs_api for p in planned):
            self.transcriber(local=False)          # a missing key stops here, before the first file
        catalog = session.catalog
        step = IntakeStep(self, session, HeaderBuilder(catalog, self.today, session.repo.tag_spellings()),
                          AkteMatcher(self.ctx.database), catalog.descriptions(), self._takeover_akten(planned))
        for p in planned:
            report.results.append(step.skip(p) if report.aborted else step.process(p))
            report.aborted = report.aborted or step.abort_reason
        stored = [r.sha256 for r in report.results if r.status == IntakeFileResult.STORED]
        report.deadlines = DeadlineList.for_intake(session.repo.by_shas(stored), self.today)
        return report

    def transcriber_for(self, source: IntakeSource) -> Transcriber:
        """the transcriber of this source - the last gate before anything is sent: a source below
        inbox/dokumente/lokal/ or marked local gets the local one, or nothing at all"""
        if self.location.in_local_zone(source.path) and not source.local:
            raise IntakeError(f"{source.path.name}: liegt unter inbox/dokumente/lokal/ und darf nicht an die "
                              "API - nichts gesendet")
        transcriber = self.transcriber(source.local)
        if source.local and transcriber.source != "lokal":
            raise IntakeError(f"{source.path.name}: darf nicht an die API - kein lokaler Transkribierer, "
                              "nichts gesendet")
        return transcriber

    def transcriber(self, local: bool) -> Transcriber:
        """one transcriber per route for the whole run (the factory is the seam tests patch)"""
        if local not in self._transcribers:
            self._transcribers[local] = TranscriberFactory.create(self.ctx, self.model, local)
        return self._transcribers[local]

    # --- first pass ----------------------------------------------------------------------------------
    def _plan(self, source: IntakeSource) -> PlannedSource:
        result = IntakeFileResult(source=self._shown(source.path), origin=source.origin, route=source.route)
        planned = PlannedSource(source, result)
        try:
            if not source.path.is_file():
                raise IntakeError(f"{source.path.name}: Datei nicht gefunden")
            result.size_bytes = source.path.stat().st_size
            planned.sha256 = result.sha256 = FileHash.sha256(source.path)
            planned.existing = self.store.find(planned.sha256)
            if planned.existing is not None:
                return planned
            self._check_unreadable_twin(planned.sha256, source.path.name)
            planned.inspection = FileInspection.of(source.path, api=not source.local)
            result.kind, result.pages = planned.inspection.kind, planned.inspection.pages
        except Exception as e:      # noqa: BLE001 - named per file below, traceback in the log
            planned.error = self.failure(e, source.path)
        return planned

    def _check_unreadable_twin(self, sha256: str, name: str) -> None:
        """a sidecar for this hash that cannot be read: the document may be in the store although
        find() cannot see it - storing it again would make a second copy. Repair the sidecar first."""
        if not self.store.root.is_dir():
            return
        for sidecar in sorted(self.store.root.glob(f"*/*_{sha256[:8]}.{StoredName.SIDECAR_EXT}")):
            try:
                Sidecar.read(sidecar)
            except SidecarError as e:
                raise IntakeError(f"{name}: liegt vermutlich schon im Archiv, aber {e} - erst die Begleitdatei "
                                  "reparieren ('finanz dokumente reindex' zeigt sie)") from None

    @staticmethod
    def _takeover_akten(planned: list[PlannedSource]) -> dict[str, tuple[str, ...]]:
        """per content hash, the Akten of all takeover sources with that content in this run (the same
        file in two Akten folders): a document stored new in this run gets all of them"""
        akten: dict[str, list[str]] = {}
        for p in planned:
            if p.source.origin == IntakeSource.AKTE and p.sha256:
                akten.setdefault(p.sha256, []).extend(p.source.presets.akten)
        return {sha: tuple(dict.fromkeys(keys)) for sha, keys in akten.items() if keys}

    def _apply_limit(self, planned: list[PlannedSource]) -> None:
        if self.limit is None:
            return
        count = 0
        for p in planned:
            if p.needs_transcription:
                count += 1
                if count > self.limit:
                    p.waiting = True
                    p.result.status = IntakeFileResult.WAITING

    def _dry(self, planned: list[PlannedSource]) -> list[IntakeFileResult]:
        key_problem = None
        if any(p.needs_api for p in planned):
            try:
                TranscriberFactory.key_source().read()      # only: is there one? never shown
            except ApiKeyMissingError as e:
                key_problem = str(e)
        for p in planned:
            r = p.result
            if p.waiting:
                continue
            if p.existing is not None:
                r.status, r.stored_path, r.title = IntakeFileResult.KNOWN, p.existing.index_path, p.existing.header.titel
                continue
            r.status = IntakeFileResult.CHECKED
            r.reason = p.error or (key_problem if p.needs_api else None)
        return [p.result for p in planned]

    def _shown(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.ctx.data_dir.root).as_posix()
        except ValueError:
            return str(path)

    @classmethod
    def failure(cls, error: Exception, path: Path) -> str:
        """the per-file failure text (reason); an unexpected exception is logged with its traceback"""
        text = cls.reason(error, path)
        if isinstance(error, (FinanzError, OSError, sqlite3.Error)):
            log.warning("intake failed: %s", text)
        else:
            log.error("intake failed unexpectedly: %s", text, exc_info=error)
        return text

    @staticmethod
    def reason(error: BaseException, path: Path) -> str:
        """the German text of a per-file failure, starting with the file name; an unexpected
        exception keeps its type and message"""
        if isinstance(error, FinanzError):
            text = str(error)
        elif isinstance(error, OSError):
            text = f"Dateifehler ({error.strerror or type(error).__name__})"
        elif isinstance(error, sqlite3.Error):
            text = f"Dokumentenindex nicht geschrieben ({type(error).__name__}: {error})"
        else:
            text = (f"unerwarteter Fehler {type(error).__name__}: {error} - die Datei bleibt liegen; "
                    "Einzelheiten im Protokoll")
        return text if text.startswith(path.name) else f"{path.name}: {text}"
