"""The read-only first pass of the intake, per source in the given order:

1. hash -> already in the store? ("schon im Archiv", no call; its place of discovery is recorded in
   the second pass);
2. the same bytes as an earlier source of this run -> a twin: it waits for that one, never a call of
   its own (the same sha256 is never in flight twice);
3. type, size, pages, text layer (FileInspection);
4. a file that would go to the API: below a bank folder (checked before the file is read), a copy of
   a bank file (BankCopies: same bytes as a file below a bank folder of this run - hashed first - or
   as a raw file of the bank import), recognised by banking, looks like a statement
   (BankStatementGuard) - refused with BankStatementError, never sent;
5. TextFingerprint of the local text: the same text as an archived document (ArchiveRepository.
   by_text_fingerprint; a hit that is itself a version leads to its main) or as an earlier source of
   this run -> a version follower, stored without an API call - only when the files are provably the
   same paper (PaperShape: same page count, a text layer on every page of both, a substantial text
   layer on both - PaperShape.MIN_WORDS_PER_PAGE words per page on average -, same annotations)
   and Gunnar has not separated any two documents of that text (nicht_fassung_von); else the normal
   way (review M6, M7);
6. the API limits (size, pages, pixels) for a file that is sent; whether its transcript fits into one
   answer (OutputLimit) and whether the same content was already paid for and cut off at the output
   limit (TruncatedCalls) - both "zu lang für einen Aufruf", nothing sent; and the pages its API call
   is charged for (CostEstimate.pages).
A failure is named for that file (PlannedSource.error); the others go on."""
from __future__ import annotations

import logging

from ...core.file_hash import FileHash
from ..archive.archive_repository import ArchiveRepository
from ..archive.sidecar import Sidecar
from ..archive.sidecar_error import SidecarError
from ..archive.stored_name import StoredName
from ..archive.text_fingerprint import TextFingerprint
from ..transcription.document_limits import DocumentLimits
from ..transcription.document_media_type import DocumentMediaType
from ..transcription.errors import DocumentTooLongError
from ..transcription.output_limit import OutputLimit
from .bank_statement_error import BankStatementError
from .cost_estimate import CostEstimate
from .file_inspection import FileInspection
from .intake_error import IntakeError
from .intake_file_result import IntakeFileResult
from .intake_source import IntakeSource
from .paper_shape import PaperShape
from .planned_source import PlannedSource

log = logging.getLogger("finanzanalyse.documents.intake")


class IntakePlanner:
    def __init__(self, intake, repo: ArchiveRepository):
        self.intake = intake
        self.repo = repo
        self._by_sha: dict[str, PlannedSource] = {}
        self._by_fingerprint: dict[str, PlannedSource] = {}
        self._archived_shapes: dict[str, PaperShape | None] = {}

    def plan(self, sources: list[IntakeSource]) -> list[PlannedSource]:
        self._note_bank_folder_files(sources)
        return [self._plan(index, source) for index, source in enumerate(sources)]

    def _note_bank_folder_files(self, sources: list[IntakeSource]) -> None:
        """first, the hashes of every source below a bank folder: a copy elsewhere in the run is
        refused whatever the order (BankCopies)"""
        for source in sources:
            if self.intake.rules.is_bank_path(source.path) is None:
                continue
            try:
                self.intake.bank_copies.note_bank_folder_file(FileHash.sha256(source.path),
                                                              self.intake.shown(source.path))
            except OSError as e:        # the file itself is refused in its own turn; its copies by content
                log.info("%s: not hashed (%s)", source.path.name, e.strerror or type(e).__name__)

    def _plan(self, index: int, source: IntakeSource) -> PlannedSource:
        intake = self.intake
        result = IntakeFileResult(source=intake.shown(source.path), origin=source.origin, route=source.route)
        p = PlannedSource(source, result, index=index)
        try:
            if not source.path.is_file():
                raise IntakeError(f"{source.path.name}: Datei nicht gefunden")
            result.size_bytes = source.path.stat().st_size
            p.sha256 = result.sha256 = FileHash.sha256(source.path)
            p.existing = intake.store.find(p.sha256)
            if p.existing is not None:
                return p
            leader = self._by_sha.get(p.sha256)
            if leader is not None:
                p.twin_of = leader
                result.kind, result.pages = leader.result.kind, leader.result.pages
                result.note = f"gleicher Inhalt wie {leader.name}"
                return p
            self._check_unreadable_twin(p.sha256, source.path.name)
            if not source.local:            # the bank rules that need no reading first (review M3, MINOR 35)
                intake.guard.check_path(source.path)
                intake.bank_copies.check(p.sha256, source.path.name)
            p.inspection = FileInspection.of(source.path, api=False)
            result.kind, result.pages = p.inspection.kind, p.inspection.pages
            if not source.local:
                intake.guard.check(source.path, p.inspection.local_text, source.original_name)
            self._by_sha[p.sha256] = p
            p.fingerprint = TextFingerprint.of(p.inspection.local_text)
            self._follow_text(p)
            if p.needs_api:         # the API limits only for a file that is sent
                DocumentLimits.check(source.path, p.inspection.media_type, p.inspection.pages)
                limit = intake.output_tokens_limit       # one answer must hold the transcript (review M2)
                OutputLimit.check(source.path.name, p.inspection.pages, p.inspection.local_text, limit)
                intake.truncated.check(p.sha256, source.path.name, limit)
                # what has no text layer cannot be checked for being a statement: shown as its own group
                result.no_text_pages = p.inspection.pages_without_text
            p.charged_pages = CostEstimate.pages(p.inspection.pages, p.inspection.local_text,
                                                 p.inspection.media_type == DocumentMediaType.TEXT)
        except BankStatementError as e:
            p.error = intake.failure(e, source.path)
            result.bank_refused = True
        except DocumentTooLongError as e:
            p.error = intake.failure(e, source.path)
            result.too_long = True
        except Exception as e:      # noqa: BLE001 - named per file, traceback in the log (Intake.failure)
            p.error = intake.failure(e, source.path)
        return p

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
                                  "reparieren ('finanz dokumente reindex' zeigt sie)") from None
