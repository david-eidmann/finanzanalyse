"""The end of every intake command ('dokumente intake', 'dokumente uebernehmen', 'akten add'): the
backup when something was stored, the report as text or JSON, the exit code (1 if any file
failed - in a dry run: if any file would fail, so a preview never looks like success when the run
would not be). Above 40 files the text is compact unless detailed (--ausfuehrlich)."""
from __future__ import annotations

import json
from typing import Sequence

from .intake_report import IntakeReport
from .intake_report_text import IntakeReportText


class IntakeOutput:
    @staticmethod
    def finish(ctx, report: IntakeReport, as_json: bool, empty_text: str, detailed: bool = False,
               head: Sequence[str] = (), tail: Sequence[str] = (), extra: dict | None = None) -> int:
        """head/tail: lines of the caller around the text report; extra: its keys in the JSON
        ('dokumente mails' adds what it selected from the mails)"""
        if report.stored_any:
            ctx.backup_if_due()
        out = ctx.output
        if as_json:
            out.line(json.dumps({**report.to_dict(), **(extra or {})}, ensure_ascii=False, indent=1))
        else:
            last = [report.not_filed.line()] if report.not_filed is not None else []
            out.lines([*head, *IntakeReportText(report, empty_text, detailed).lines(), *tail, *last], prefix="")
        if report.not_filed is not None and report.not_filed.lost:
            out.error(f"Gunnar, die Liste 'nicht aufgenommen' wurde nicht geschrieben ({report.not_filed.problem}) - "
                      "was dieser Lauf nicht abgelegt hat, steht dort nicht; den Lauf wiederholen.")
        if report.aborted:
            out.error(f"Gunnar, Lauf abgebrochen: {report.aborted}")
        if report.would_fail:
            out.error(f"Gunnar, im echten Lauf würden {len(report.would_fail)} Datei(en) scheitern (Gründe in der "
                      "Vorschau, JSON 'wuerde_scheitern') - sie blieben, wo sie sind.")
        if report.failed:
            out.error(f"{len(report.failed)} Datei(en) nicht abgelegt - sie bleiben, wo sie sind.")
        if not report.ok or (report.not_filed is not None and report.not_filed.lost):
            return 1
        return 0
