"""The computation of the possible duplicates (design section 4, /api/dubletten): started only on request
('Jetzt berechnen'), one at a time, in a background thread with its own read-only connection; VersionListing
.report does the work and calls back with its progress. The result is kept in memory with the index stamp it
was computed at (the page shows 'veraltet' when the index changed since) until the server stops. cancel() -
when the server stops - makes the next progress call raise JobCancelled, which aborts the run, and stops a
running statement of the job's connection (ArchiveReader cancelled). No deadline: the run may take minutes.
A failure becomes status 'fehler' with a German text; the details go to the log only."""
from __future__ import annotations

import datetime as dt
import logging
import threading

from ..core.data_dir import DataDir
from ..documents.versions.version_listing import VersionListing
from ..documents.versions.version_report import VersionReport
from .archive_reader import ArchiveReader
from .duplicates_state import DuplicatesState
from .job_cancelled import JobCancelled

log = logging.getLogger("finanzanalyse.ui.duplicates")


class DuplicatesJob:
    EMPTY, RUNNING, DONE, FAILED = "leer", "laeuft", "fertig", "fehler"
    FAILED_TEXT = "Gunnar, die Berechnung ist fehlgeschlagen - Einzelheiten stehen im Log (finanzanalyse.log)."
    CANCELLED_TEXT = "Die Berechnung wurde abgebrochen."

    def __init__(self, data_dir: DataDir, now=dt.datetime.now):
        self.data_dir = data_dir
        self.now = now
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._state = DuplicatesState(self.EMPTY, None, None, 0, None, None, None, None)

    @property
    def state(self) -> DuplicatesState:
        with self._lock:
            return self._state

    def start(self) -> bool:
        """start a computation unless one runs; True when started"""
        with self._lock:
            if self._state.status == self.RUNNING or self._cancel.is_set():
                return False
            previous = self._state
            self._state = DuplicatesState(self.RUNNING, self._now(), None, 0, None, None,
                                          previous.report, previous.stamp)
            self._thread = threading.Thread(target=self._run, name="dubletten", daemon=True)
            self._thread.start()
        log.info("duplicates computation started")
        return True

    def cancel(self, wait: float = 10.0) -> None:
        """stop a running computation (the server stops); waits for the thread at most 'wait' seconds"""
        self._cancel.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(wait)

    def _run(self) -> None:
        try:
            with ArchiveReader(self.data_dir, cancelled=self._cancel.is_set) as reader:
                stamp = reader.repo.index_stamp()
                report = VersionListing(reader.repo).report(progress=self._progress)
        except JobCancelled:
            log.info("duplicates computation cancelled")
            self._finish(self.FAILED, self.CANCELLED_TEXT)
        except Exception:  # noqa: BLE001 - shown to Gunnar as 'fehler', details in the log
            if self._cancel.is_set():       # a statement stopped by the cancel
                log.info("duplicates computation cancelled during a query")
                self._finish(self.FAILED, self.CANCELLED_TEXT)
                return
            log.exception("duplicates computation failed")
            self._finish(self.FAILED, self.FAILED_TEXT)
        else:
            log.info("duplicates computation done: %d pairs checked, %d texts compared",
                     report.pairs_checked, report.texts_compared)
            self._finish(self.DONE, None, report, stamp)

    def _progress(self, done: int, total: int | None) -> None:
        if self._cancel.is_set():
            raise JobCancelled("abgebrochen")
        with self._lock:
            s = self._state
            self._state = DuplicatesState(s.status, s.started, None, done, total, None, s.report, s.stamp)

    def _finish(self, status: str, error: str | None, report: VersionReport | None = None,
                stamp: str | None = None) -> None:
        with self._lock:
            s = self._state
            if report is None:           # a failure keeps nothing of a run, but the last good result stays
                report, stamp = s.report, s.stamp
            self._state = DuplicatesState(status, s.started, self._now(), s.done, s.total, error, report, stamp)

    def _now(self) -> dt.datetime:
        return self.now().replace(microsecond=0)
