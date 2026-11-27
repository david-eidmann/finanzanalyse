"""The step every akten command starts with: find the tree, rebuild the index, tell Gunnar about
problems (in full for 'akten sync', as one line otherwise)."""
from __future__ import annotations

import datetime as dt

from .akten_root import AktenRoot
from .akten_sync import AktenSync
from .documents_error import DocumentsError
from .sync_problem import SyncProblem
from .sync_report import SyncReport


class AktenIndex:
    def __init__(self, ctx):
        self.ctx = ctx
        self.root = AktenRoot.from_context(ctx)

    def refresh(self, verbose: bool = False, quiet: bool = False) -> SyncReport:
        """quiet: no console text at all (machine-readable output follows), problems only in the log"""
        report = AktenSync(self.ctx.database, self.root).run()
        out = self.ctx.output
        if verbose:
            out.info(f"Gunnar, Akten-Index neu aufgebaut aus {self.root.path}: {report.summary()}.")
            if report.links_reattached:
                out.line(f"  {report.links_reattached} Buchungs-Verknüpfung(en) umbenannter Dokumente nachgezogen")
            for kind, problems in report.by_kind().items():
                out.line(f"  {SyncProblem.KIND_LABELS[kind]} ({len(problems)}):")
                out.lines((p.line() for p in problems), prefix="    ")
        elif report.problems and not quiet:
            out.warn(f"{len(report.problems)} Probleme im Aktenbaum - 'finanz akten sync' zeigt sie.")
        return report

    @staticmethod
    def parse_day(text: str | None) -> dt.date:
        """--stichtag JJJJ-MM-TT, default today"""
        if not text:
            return dt.date.today()
        try:
            return dt.date.fromisoformat(text)
        except ValueError:
            raise DocumentsError(f"--stichtag {text!r}: Datum JJJJ-MM-TT erwartet") from None
