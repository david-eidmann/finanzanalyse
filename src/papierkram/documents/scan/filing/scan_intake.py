"""Hands staged scan documents to the archive's own Intake (no second archive) and gives back each one's
IntakeFileResult. The sources bring their result (prepared, no call) or are local (blocked feeds, stored
without transcript); they stay where they are (remove_after False) - the caller removes the staged PDFs.
The archive run lock is held by 'scan lauf' already (re-entrant)."""
from __future__ import annotations

import datetime as dt

from ...intake.intake import Intake
from ...intake.intake_file_result import IntakeFileResult
from ...intake.intake_source import IntakeSource
from ..scan_error import ScanError


class ScanIntake:
    BATCH = 20          # documents per intake run (a crash loses at most this many plan entries - see FilingStage)

    def __init__(self, ctx, today: dt.date | None = None):
        self.intake = Intake(ctx, quiet=True, today=today)

    def file(self, sources: list[IntakeSource]) -> list[IntakeFileResult]:
        """one result per source, in the order of sources"""
        if not sources:
            return []
        report = self.intake.run(sources)
        by_source = {r.source: r for r in report.results}
        results = []
        for source in sources:
            result = by_source.get(self.intake.shown_source(source))
            if result is None:
                raise ScanError(f"{source.original_name}: die Aufnahme hat kein Ergebnis für dieses Dokument gemeldet")
            results.append(result)
        return results
