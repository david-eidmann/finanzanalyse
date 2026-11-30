"""The list 'nicht aufgenommen' of one intake run (Intake.run calls record() in a finally, so an aborted
run records what it knows):

- the entries the callers collected before the intake (left_out: folder walk - other types,
  excluded files and folders, boilerplate, unreadable folders -, drop-zone sub-folders, mail
  attachments left out or in unreadable mails) and those of the ZIP archives (add: members not
  taken, an archive refused as a whole; a real run removes the entry of an archive it unpacked - its
  members have entries of their own);
- per planned source: archived (stored, already known, stored as a version - decided by the
  archive, not by the status: a file whose release failed after storing is archived) -> its key goes
  to archived_keys (its entry disappears); otherwise an entry with the class of its failure
  (PlannedSource.failure, FailureReason) - a real run: nothing set means it was never tried
  ('nicht_versucht': budget, --limit, abort, a twin or version whose leader failed); a source the run
  did not even plan (aborted before) is 'nicht_versucht' as well;
- a preview (--dry-run) records only what is certain without trying (NotFiledReason.certain_untried:
  every left-out source and the failures met before any call) - never 'would be new', 'waits for
  budget', 'key missing' - and deletes entries only by the archived rules; tries count real runs only.

Writing: a real run under the run lock it holds; a preview takes ArchiveRunLock only for the moment
of the write - lock busy or database busy: the list is not refreshed and the report says so
(NotFiledRecord). Nothing else is written by a preview."""
from __future__ import annotations

import logging
import sqlite3

from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_list import NotFiledList
from ..notfiled.not_filed_listing import NotFiledListing
from ..notfiled.not_filed_reason import NotFiledReason
from .archive_run_busy_error import ArchiveRunBusyError
from .archive_run_lock import ArchiveRunLock
from .failure_reason import FailureReason
from .intake_error import IntakeError
from .intake_file_result import IntakeFileResult
from .intake_source import IntakeSource
from .not_filed_record import NotFiledRecord
from .planned_source import PlannedSource

log = logging.getLogger("finanzanalyse.documents.intake")


class NotFiledRun:
    _WAITS = {IntakeFileResult.WAIT_LIMIT: "nicht versucht - --limit erreicht",
              IntakeFileResult.WAIT_BUDGET: "nicht versucht - das Budget des Laufs war erreicht",
              IntakeFileResult.WAIT_LEADER: "nicht versucht"}

    def __init__(self, intake, left_out: list[NotFiledEntry] | None = None):
        self.intake = intake
        self.left_out = list(left_out or [])
        self.cleared: list[str] = []        # keys of places that are settled although not planned (an unpacked ZIP)

    def add(self, entries: list[NotFiledEntry], cleared: list[str]) -> None:
        """the entries of ZIP archives (ZipExpansion: members not taken, archives refused) and the keys of
        the archives that were unpacked - a real run removes their old entries"""
        self.left_out += entries
        self.cleared += cleared

    # --- collecting ----------------------------------------------------------------------------------
    def collect(self, sources: list[IntakeSource], planned: list[PlannedSource],
                real_run: bool) -> tuple[list[NotFiledEntry], list[str]]:
        """(entries, archived_keys) of this run"""
        entries = [e for e in self.left_out if real_run or e.reason.certain_untried]
        archived: list[str] = list(self.cleared) if real_run else []
        for index, source in enumerate(sources):
            p = planned[index] if index < len(planned) else None
            if p is None:
                if real_run:
                    entries.append(source.not_filed(FailureReason.NOT_TRIED,
                                                    "nicht versucht - der Lauf endete, bevor die Datei geprüft wurde"))
                continue
            if self._archived(p, real_run):
                archived.append(source.not_filed(FailureReason.NOT_TRIED, "").source_key)
                continue
            reason = p.failure or FailureReason.NOT_TRIED
            if real_run or (p.failure is not None and p.failure.certain_untried):
                entries.append(source.not_filed(reason, self._text(p), sha256=p.sha256 or ""))
        return entries, archived

    def _archived(self, p: PlannedSource, real_run: bool) -> bool:
        if p.existing is not None or p.result.status in (IntakeFileResult.STORED, IntakeFileResult.KNOWN):
            return True
        if real_run and p.sha256 and p.result.status == IntakeFileResult.FAILED:
            try:        # stored, but a later step failed (releasing the source)
                return self.intake.store.find(p.sha256) is not None
            except Exception as e:      # noqa: BLE001 - unknown: keep it on the list (the index hides it if archived)
                log.warning("%s: archive not checked for the list (%s)", p.name, e)
        return False

    def _text(self, p: PlannedSource) -> str:
        r = p.result
        if r.reason:
            prefix = f"{p.name}: "
            return r.reason[len(prefix):] if r.reason.startswith(prefix) else r.reason
        if r.status == IntakeFileResult.WAITING:
            text = self._WAITS.get(r.wait_reason, "nicht versucht")
            return f"{text} ({r.note})" if r.note else text
        return "nicht versucht - der Lauf endete vorher"

    # --- writing -------------------------------------------------------------------------------------
    def record(self, sources: list[IntakeSource], planned: list[PlannedSource], real_run: bool) -> NotFiledRecord:
        """writes the list; never raises - a failure is in the record (the report names it)"""
        db = self.intake.ctx.database
        written, problem = 0, None
        try:
            entries, archived = self.collect(sources, planned, real_run)
            if real_run:        # the caller holds the run lock
                NotFiledList(db).record(entries, archived, True, self.intake.today)
            else:
                with ArchiveRunLock(self.intake.ctx.data_dir):
                    NotFiledList(db).record(entries, archived, False, self.intake.today)
            written = len({e.source_key for e in entries})
        except ArchiveRunBusyError:     # a preview while another run holds the lock
            problem = "ein anderer Archivlauf läuft"
        except IntakeError as e:        # the lock file cannot be read or taken
            problem = str(e)
        except sqlite3.OperationalError as e:
            problem = f"Datenbank belegt oder nicht beschreibbar ({e})"
        except Exception as e:      # noqa: BLE001 - the run's own result stays the one reported; named below
            log.error("list 'nicht aufgenommen' not written", exc_info=e)
            problem = f"{type(e).__name__}: {e}"
        if problem is not None:
            log.warning("list 'nicht aufgenommen' not refreshed: %s", problem)
        failed = left_out = None
        try:
            counts = NotFiledListing(db).counts()
            failed, left_out = (sum(counts[k].values()) for k in (NotFiledReason.FAILED, NotFiledReason.LEFT_OUT))
        except Exception as e:      # noqa: BLE001 - only the count line is missing then
            log.warning("list 'nicht aufgenommen' not counted: %s", e)
        return NotFiledRecord(real_run, problem is None, written, failed, left_out, problem)
