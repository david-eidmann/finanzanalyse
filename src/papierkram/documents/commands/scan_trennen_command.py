"""papierkram scan trennen D12 12.5: a new scan document starts at page 12.5 - it and the pages after it (in
D12's order) become a new document (PlanEditor.split). Saves the plan, rewrites the review page."""
from __future__ import annotations

from ...cli.command import Command
from ..scan.review.plan_fix import PlanFix


class ScanTrennenCommand(Command):
    def configure(self, parser):
        parser.add_argument("dokument", help="das Dokument, z. B. D12")
        parser.add_argument("seite", help="die erste Seite des neuen Dokuments, z. B. 12.5 (PDF 12, Seite 5)")

    def run(self, args, ctx) -> int:
        with PlanFix(ctx) as fix:
            old = fix.editor.document(args.dokument)
            new = fix.editor.split(args.dokument, args.seite)
            return fix.finish(f"{old.ref} ist ab Seite {args.seite.strip()} geteilt, neu: {new.ref}", [old.nr, new.nr])
