"""The read-only first pass of the intake, per source in the given order:

0. its place is on the exclusion record (Intake.excluded_sources: Gunnar excluded it with 'dokumente
   ausschliessen') -> left out before the file is opened or hashed, 'ausgeschlossen' on the list
   (ExcludedSourceError); after hashing the same for an excluded content (not for one already in
   the store);
1. hash -> already in the store? ("schon im Archiv", no call; its place of discovery is recorded in
   the second pass); else on the removal record (RemovalRecord: Gunnar removed that content) -> left
   out on purpose, 'entfernt' on the list 'nicht aufgenommen' (RemovedDocumentError);
2. the same bytes as an earlier source of this run -> a twin: it waits for that one, never a call of
   its own (the same sha256 is never in flight twice);
3. type, size, pages, text layer (FileInspection, through DocumentReader: a password-protected or
   broken PDF fails here and is never sent; a PDF only the local reader cannot open goes on without
   a text layer). A lokal source without a local text - a scan, an image, a PDF the local reader
   cannot open, a password-protected or broken file - is stored without a transcript
   (FileInspection.no_transcript, NoTranscript; IntakeFileResult.no_transcript, counted in the preview);
4. a file that would go to the API: below a whole bank folder or not a PDF in a mixed one (checked
   before the file is read), a copy of a bank file (BankCopies: same bytes as a file this run refuses
   as a bank document - those are found first - or as a raw file of the bank import), recognised by
   banking, looks like a statement, not checkable in a mixed bank folder (BankStatementGuard) -
   refused with BankStatementError, never sent; a file a mixed bank folder releases is marked
   (IntakeFileResult.mixed_bank_folder, its own group in the preview); a file whose content Gunnar
   released ([freigabe] bankunterlagen_sha256, BankRule/BankRelease) passes every one of these rules
   and is marked (IntakeFileResult.bank_released, its own group in the preview and the run);
5. TextFingerprint of the local text: the same text as an archived document (ArchiveRepository.
   by_text_fingerprint; a hit that is itself a version leads to its main) or as an earlier source of
   this run -> a version follower, stored without an API call - only when the files are provably the
   same paper (PaperShape: same page count, a text layer on every page of both, a substantial text
   layer on both - PaperShape.MIN_WORDS_PER_PAGE words per page on average -, same annotations)
   and Gunnar has not separated any two documents of that text (nicht_fassung_von); else the normal
   way (review M6, M7);
6. the API limits (size, pages, pixels) for a file that is sent; how many calls its transcript needs
   (PageRanges: a long PDF in page ranges, the same plan RangedTranscriber calls; what cannot be
   split - a long .txt, one page alone too long - is "zu lang für einen Aufruf"); whether the same
   content already failed after a
   paid call (PaidFailures: refused, cut off, unreadable answer, store failure ... - "schon bezahlt und
   gescheitert" unless --nochmal, or a cut-off one with a higher output limit now) - nothing sent; and
   the pages its API calls are charged for (CostEstimate.pages; a PDF whose page count is unknown:
   PageRanges.pages_from_size, said so in the preview).
A file of a locally read type (FileInspection.header_only: docx, xlsx, csv, html ...) goes through
the same steps: its bank check is BankRule with the extracted text and tables (and the zip it came
from); then ONE header-only call - no byte, page or output limits (never "zu lang"), priced by the
length of its text (PlannedSource.header_chars, CostEstimate.document); the paid-failure memory as
for every API document. A file that is no paper (NotPaperworkError: a type left out on purpose, a
decoration html) is named as left out (IntakeFileResult.left_out), not as a failure.
A source with a prepared result (IntakeSource.prepared) goes through steps 1-3 like any file; its
bytes are never sent by the intake, so the bank rules of step 4 and the API limits, the paid-failure
memory and the cost of step 6 do not apply. It never takes the version shortcut of step 5: its PDF (a
scan) has no text layer, and its transcript is not a local text layer - it is stored with its own
result; textabdruck stays the fingerprint of its local text (normally none). An API result for a
local source or one below a lokal/ folder is refused (fail closed, IntakeError).
A failure is named for that file (PlannedSource.error); the others go on."""
from __future__ import annotations

import logging

from ...core.file_hash import FileHash
from ..notfiled.not_filed_reason import NotFiledReason
from ..archive.archive_repository import ArchiveRepository
from ..archive.sidecar import Sidecar
from ..archive.sidecar_error import SidecarError
from ..archive.stored_name import StoredName
from ..archive.text_fingerprint import TextFingerprint
from ..transcription.document_limits import DocumentLimits
from ..transcription.document_media_type import DocumentMediaType
from ..transcription.errors import DocumentTooLongError, UnreadableDocumentError
from ..transcription.output_limit import OutputLimit
from ..transcription.page_ranges import PageRanges
from .bank_statement_error import BankStatementError
from .cost_estimate import CostEstimate
from .excluded_source_error import ExcludedSourceError
from .failure_reason import FailureReason
from .file_inspection import FileInspection
from .intake_error import IntakeError
from .intake_file_result import IntakeFileResult
from .intake_source import IntakeSource
from .paid_failure_error import PaidFailureError
from .paper_shape import PaperShape
from .planned_source import PlannedSource
from .removed_document_error import RemovedDocumentError
from ..removal.removal_entry import RemovalEntry
from ..removal.removal_record import RemovalRecord

log = logging.getLogger("papierkram.documents.intake")


class IntakePlanner:
    def __init__(self, intake, repo: ArchiveRepository):
        self.intake = intake
        self.repo = repo
        self._by_sha: dict[str, PlannedSource] = {}
        self._by_fingerprint: dict[str, PlannedSource] = {}
        self._archived_shapes: dict[str, PaperShape | None] = {}
        self._removal: dict[str, RemovalEntry] | None = None

    def _removed(self) -> dict[str, RemovalEntry]:
        """the removal record, read once per run (an unreadable record stops the run: fail closed)"""
        if self._removal is None:
            self._removal = RemovalRecord(self.intake.ctx.data_dir).blocking()
        return self._removal

    def plan(self, sources: list[IntakeSource]) -> list[PlannedSource]:
        self._note_bank_folder_files(sources)
        return [self._plan(index, source) for index, source in enumerate(sources)]

    def _note_bank_folder_files(self, sources: list[IntakeSource]) -> None:
        """first, the hashes of every source refused as a bank document - each file below a whole bank
        folder, the refused files of a mixed one (BankStatementGuard.is_refused_bank_file; a mixed
        folder's files are read for that): a copy elsewhere in the run is refused whatever the order
        (BankCopies); a copy of a file a mixed folder releases is not"""
        for source in sources:
            if not self.intake.guard.is_refused_bank_file(source.path, source.original_name):
                continue
            try:
                self.intake.bank_copies.note_bank_folder_file(FileHash.sha256(source.path),
                                                              self.intake.shown(source.path), source.path)
            except OSError as e:        # the file itself is refused in its own turn; its copies by content
                log.info("%s: not hashed (%s)", source.path.name, e.strerror or type(e).__name__)

    def _plan(self, index: int, source: IntakeSource) -> PlannedSource:
        intake = self.intake
        result = IntakeFileResult(source=intake.shown_source(source), origin=source.origin, route=source.route,
                                  private_name=source.private_name)
        p = PlannedSource(source, result, index=index)
        try:
            excluded = intake.excluded_sources()
            place = excluded.by_key(source.not_filed(NotFiledReason.EXCLUDED, "").source_key)
            if place is not None:           # Gunnar excluded this source: not even hashed
                raise ExcludedSourceError(source.path.name, place)
            if not source.path.is_file():
                raise IntakeError(f"{source.path.name}: Datei nicht gefunden")
            result.size_bytes = source.path.stat().st_size
            p.sha256 = result.sha256 = FileHash.sha256(source.path)
            p.existing = intake.store.find(p.sha256)
            if p.existing is not None:
                return p
            content = excluded.by_sha(p.sha256)
            if content is not None:         # the content of a source Gunnar excluded, found at another place
                raise ExcludedSourceError(source.path.name, content)
            removed = self._removed().get(p.sha256)
            if removed is not None:         # Gunnar took this content out of the archive: left out
                result.removed = True
                raise RemovedDocumentError(source.path.name, removed)
            leader = self._by_sha.get(p.sha256)
            if leader is not None:
                p.twin_of = leader
                result.kind, result.pages = leader.result.kind, leader.result.pages
                result.note = f"gleicher Inhalt wie {leader.name}"
                return p
            self._check_unreadable_twin(p.sha256, source.path.name)
            if source.prepared is not None:
                self._plan_prepared(p)
                return p
            if not source.local:            # the bank rules that need no reading first (review M3, MINOR 35)
                intake.guard.check_path(source.path)
                intake.guard.check_copy(p.sha256, source.path.name, source.path)
            p.inspection = inspection = self._inspect(source)
            result.kind, result.pages = inspection.kind, inspection.pages
            if source.local:
                result.no_transcript = inspection.no_transcript
            else:
                intake.guard.check(source.path, inspection.local_text, source.original_name,
                                   inspection.locally_unreadable, extracted=inspection.extracted,
                                   container_name=source.container)
                result.bank_released = intake.guard.is_released(p.sha256)     # Gunnar's release list
                if not result.bank_released:
                    result.mixed_bank_folder = intake.rules.is_mixed_bank_path(source.path)    # released by it
            self._by_sha[p.sha256] = p
            if inspection.header_only:       # one header-only call on the extracted text, never zu_lang
                p.header_chars = len(inspection.extracted.text)
                result.header_only = True
            p.fingerprint = TextFingerprint.of(p.inspection.local_text)
            self._follow_text(p)
            if p.needs_api:         # the API limits only for a file that is sent
                limit = intake.call_limit(p.header_only)    # every answer must hold its part (review M2)
                if not p.header_only:   # its bytes are never sent: no byte, page or output limits
                    DocumentLimits.check(source.path, inspection.media_type, inspection.pages)
                    p.calls = self._calls(source.path.name, inspection, limit)
                result.calls = p.calls
                intake.paid_failures.check(p.sha256, source.path.name, limit, intake.retry_paid)
                # what has no text layer cannot be checked for being a statement: shown as its own group
                result.no_text_pages = inspection.pages_without_text
            if inspection.media_type == DocumentMediaType.PDF and inspection.pages is None:
                p.charged_pages = PageRanges.pages_from_size(inspection.size_bytes)    # page count unknown
                result.estimate_from_size = True
            else:
                p.charged_pages = CostEstimate.pages(inspection.pages, inspection.local_text,
                                                     inspection.media_type == DocumentMediaType.TEXT)
        except Exception as e:      # noqa: BLE001 - named per file, traceback in the log (Intake.failure)
            p.error, p.failure = intake.failure(e, source.path), FailureReason.of(e)
            result.bank_refused = isinstance(e, BankStatementError)
            result.too_long = isinstance(e, DocumentTooLongError)
            result.paid_failure = isinstance(e, PaidFailureError)
            result.left_out = p.failure.kind == NotFiledReason.LEFT_OUT     # no paper: not a failure
        return p

    def _plan_prepared(self, p: PlannedSource) -> None:
        """a source with its own result: inspected (kind, pages), no bank rule, no limits, no version
        shortcut - its result decides what is stored"""
        source, result = p.source, p.source.prepared
        if result.quelle == "api" and (source.local or self.intake.location.in_local_zone(source.path)):
            raise IntakeError(f"{source.path.name}: bringt eine Abschrift der API mit, ist aber lokal (nie an die "
                              "API) - nicht abgelegt")
        p.inspection = inspection = self._inspect(source)
        p.result.kind, p.result.pages = inspection.kind, inspection.pages
        p.result.note = "Abschrift mitgebracht (kein Aufruf)"
        self._by_sha[p.sha256] = p
        p.fingerprint = TextFingerprint.of(inspection.local_text)

    @staticmethod
    def _inspect(source: IntakeSource) -> FileInspection:
        """FileInspection.of; a file the local readers refuse (password, broken) fails here - unless it
        is a lokal source: that one is archived without a transcript (its own papers, never sent)"""
        try:
            return FileInspection.of(source.path, api=False)
        except UnreadableDocumentError as e:
            if not source.local:
                raise
            log.info("%s: not readable locally (%s) - stored without transcript", source.path.name, type(e).__name__)
            return FileInspection.unopened(source.path, e)

    @staticmethod
    def _calls(name: str, inspection: FileInspection, max_tokens: int) -> int:
        """the API calls of a file: a PDF with a known page count in page ranges (PageRanges.plan, the
        plan RangedTranscriber will call - raises DocumentTooLongError only for a page alone too
        long); anything else in one call, which must hold the whole transcript (OutputLimit). A PDF
        whose page count is unknown goes in one call (it cannot be split)."""
        if inspection.media_type == DocumentMediaType.PDF and inspection.pages:
            return len(PageRanges.plan(name, inspection.pages, inspection.local_text, max_tokens))
        OutputLimit.check(name, inspection.pages, inspection.local_text, max_tokens)
        return 1

    def _follow_text(self, p: PlannedSource) -> None:
        if not p.fingerprint:
            return
        p.shape = PaperShape.of(p.source.path, p.inspection)
        hits = self.repo.by_text_fingerprint(p.fingerprint)
        if not p.shape.complete:        # a page without text or unreadable annotations: never the shortcut
            other = f"Dokument {hits[0].sha256[:8]}" if hits else getattr(self._by_fingerprint.get(p.fingerprint),
                                                                          "name", None)
            if other:
                p.result.note = f"gleicher Text wie {other}, aber {self._differs(p.shape, p.shape)} - normaler Weg"
            return
        if hits:
            main = self._archived_main(p, hits)
            if not main:
                return
            p.version_main = main
        else:
            leader = self._by_fingerprint.get(p.fingerprint)
            if leader is None:
                self._by_fingerprint[p.fingerprint] = p
                return
            if not p.shape.same_paper_as(leader.shape):
                p.result.note = f"gleicher Text wie {leader.name}, aber {self._differs(p.shape, leader.shape)} - normaler Weg"
                return
            if leader.version_main:
                p.version_main = leader.version_main
            else:
                p.version_leader = leader.version_leader or leader
        p.result.note = "gleicher Text wie " + (f"Dokument {p.version_main[:8]}" if p.version_main
                                                else p.version_leader.name)

    def _archived_main(self, p: PlannedSource, hits: list) -> str:
        """the main id of the archived document with this text ("" = no shortcut): a main itself
        before a version, a version leads to its main - unless any two documents of that text or of
        the main's group are separated (nicht_fassung_von) or the files are not the same paper"""
        mains = [h for h in hits if not h.version_of]
        main_id = mains[0].sha256 if mains else hits[0].version_of
        group = {h.sha256: h for h in (*hits, *self.repo.by_shas([main_id]), *self.repo.versions_of(main_id))}
        if any(set(doc.not_version_of) & set(group) for doc in group.values()):
            p.result.note = (f"gleicher Text wie Dokument {main_id[:8]}, aber Dokumente dieses Textes sind als "
                             "verschieden vermerkt (nicht_fassung_von) - normaler Weg")
            return ""
        shape = self._archived_shape(main_id)
        if shape is None or not p.shape.same_paper_as(shape):
            what = self._differs(p.shape, shape) if shape is not None else "das Original ist nicht lesbar"
            p.result.note = f"gleicher Text wie Dokument {main_id[:8]}, aber {what} - normaler Weg"
            return ""
        return main_id

    def _archived_shape(self, sha256: str) -> PaperShape | None:
        """the shape of the archived original (read once per run; None: not in the store or unreadable)"""
        if sha256 not in self._archived_shapes:
            shape = None
            doc = self.intake.store.find(sha256)
            if doc is not None:
                try:
                    shape = PaperShape.of(doc.original_path, FileInspection.of(doc.original_path, api=False))
                except Exception as e:      # noqa: BLE001 - not comparable: no shortcut (fail closed)
                    log.info("%s: archived original not comparable (%s)", sha256[:8], type(e).__name__)
            self._archived_shapes[sha256] = shape
        return self._archived_shapes[sha256]

    @staticmethod
    def _differs(mine: PaperShape, other: PaperShape) -> str:
        for shape, where in ((mine, "hier"), (other, "dort")):
            if shape.pages_without_text:
                return f"{where} {shape.pages_without_text} Seite(n) ohne Textschicht"
            if shape.annotations is None:
                return f"{where} Anmerkungen/Formularfelder nicht lesbar"
            if not shape.substantial:
                return (f"{where} nur {shape.words_per_page:.0f} Wörter je Seite (unter "
                        f"{PaperShape.MIN_WORDS_PER_PAGE}, z. B. nur eine Fußzeile)")
        if mine.pages != other.pages:
            return f"{mine.pages or 1} statt {other.pages or 1} Seite(n)"
        return "andere Formularfelder oder Anmerkungen"

    def _check_unreadable_twin(self, sha256: str, name: str) -> None:
        """a sidecar for this hash that cannot be read: the document may be in the store although
        find() cannot see it - storing it again would make a second copy. Repair the sidecar first."""
        store = self.intake.store
        if not store.root.is_dir():
            return
        for sidecar in sorted(store.root.glob(f"*/*_{sha256[:8]}.{StoredName.SIDECAR_EXT}")):
            try:
                Sidecar.read(sidecar)
            except SidecarError as e:
                raise IntakeError(f"{name}: liegt vermutlich schon im Archiv, aber {e} - erst die Begleitdatei "
                                  "reparieren ('papierkram dokumente reindex' zeigt sie)") from None
