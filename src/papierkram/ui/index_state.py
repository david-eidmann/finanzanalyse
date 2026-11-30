"""The state of the archive index as 'papierkram ui' found it at its start (design section 2, step 1): refreshed
from the sidecars like every reading command (ArchiveSession), with the problems the refresh named - or
deliberately not refreshed because an archive run holds the run lock (a refresh holds the write lock while it
hashes every sidecar and could make a paid intake step fail with 'database is locked'), or because another
command held the database longer than the busy timeout. The page shows which."""
from __future__ import annotations

import datetime as dt
import logging
import sqlite3
from dataclasses import dataclass, field
from typing import Callable

from ..core.data_dir import DataDir
from ..documents.archive.archive_problem import ArchiveProblem
from ..documents.archive.archive_session import ArchiveSession
from ..documents.intake.archive_run_lock import ArchiveRunLock

log = logging.getLogger("papierkram.ui.index")


@dataclass(frozen=True)
class IndexState:
    refreshed_at: dt.datetime | None
    note: str | None = None
    run_holder: str | None = None
    problems: tuple[ArchiveProblem, ...] = field(default=())

    @classmethod
    def at_start(cls, ctx, holder: Callable[[DataDir], str | None] | None = None,
                 now: Callable[[], dt.datetime] = dt.datetime.now) -> "IndexState":
        """holder: ArchiveRunLock.holder (tests inject their own)"""
        running = (holder or ArchiveRunLock.holder)(ctx.data_dir)
        if running is not None:
            log.info("index not refreshed at start: archive run %s", running)
            return cls(None, f"Beim Start lief ein Archivlauf ({running}) - der Index wurde deshalb nicht "
                             "aufgefrischt. Was der Lauf ablegt, erscheint trotzdem; von Hand geänderte "
                             "Begleitdateien erst nach einem Neustart von 'papierkram ui'.", running)
        try:
            report = ArchiveSession(ctx).report
        except sqlite3.OperationalError as e:
            if "locked" not in str(e) and "busy" not in str(e):
                raise
            log.warning("index not refreshed at start: %s", e)
            return cls(None, "Die Datenbank war beim Start von einem anderen Kommando belegt - der Index wurde "
                             "nicht aufgefrischt. Nach dessen Ende 'papierkram ui' neu starten.")
        return cls(now().replace(microsecond=0), None, None, tuple(report.problems))

    @property
    def hidden(self) -> int:
        return sum(1 for p in self.problems if p.hides_document)

    def summary_dict(self) -> dict:
        """the 'index' part of /api/app"""
        return {"aufgefrischt": self._refreshed(), "hinweis": self.note, "archivlauf": self.run_holder,
                "probleme": len(self.problems), "versteckt": self.hidden}

    def problems_dict(self) -> dict:
        """the 'index' part of /api/nicht_aufgenommen"""
        return {"aufgefrischt": self._refreshed(), "hinweis": self.note,
                "probleme": [{"art": p.kind, "art_text": ArchiveProblem.KIND_LABELS[p.kind], "pfad": p.path,
                              "text": p.text, "versteckt": p.hides_document} for p in self.problems]}

    def _refreshed(self) -> str | None:
        return None if self.refreshed_at is None else self.refreshed_at.isoformat()
