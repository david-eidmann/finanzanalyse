"""The end of every intake command ('dokumente intake', 'dokumente uebernehmen', 'akten add'): the
backup when something was stored, the report as text or JSON, the exit code (1 if any file
failed)."""
from __future__ import annotations

import json

from .intake_report import IntakeReport
from .intake_report_text import IntakeReportText


class IntakeOutput:
    @staticmethod
    def finish(ctx, report: IntakeReport, as_json: bool, empty_text: str) -> int:
        if report.stored_any:
            ctx.backup_if_due()
        out = ctx.output
        if as_json:
            out.line(json.dumps(report.to_dict(), ensure_ascii=False, indent=1))
        else:
            out.lines(IntakeReportText(report, empty_text).lines(), prefix="")
        if report.aborted:
            out.error(f"Gunnar, Lauf abgebrochen: {report.aborted}")
        if not report.ok:
            out.error(f"{len(report.failed)} Datei(en) nicht abgelegt - sie bleiben, wo sie sind.")
            return 1
        return 0
