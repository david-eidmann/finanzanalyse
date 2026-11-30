"""A consistent snapshot of the DuplicatesJob for one answer: status, times, progress, error text, the last
result and the index stamp it was computed at."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from ..documents.versions.version_report import VersionReport


@dataclass(frozen=True)
class DuplicatesState:
    status: str
    started: dt.datetime | None
    finished: dt.datetime | None
    done: int
    total: int | None
    error: str | None
    report: VersionReport | None
    stamp: str | None
