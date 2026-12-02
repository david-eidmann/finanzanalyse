"""papierkram scan verbinden D12 D13 [D14...]: the documents become one (the first number stays), in the
given order, each keeping its own page order (PlanEditor.merge). Saves the plan, rewrites the review page."""
from __future__ import annotations

from ...cli.command import Command
from ..scan.review.plan_fix import PlanFix


class ScanVerbindenCommand(Command):
    def configure(self, parser):
        parser.add_argument("dokumente", nargs="+", metavar="DOKUMENT",
                            help="mindestens zwei Dokumente, z. B. D12 D13 (Reihenfolge = Seitenfolge)")

    def run(self, args, ctx) -> int:
        with PlanFix(ctx) as fix:
            refs = [fix.editor.document(r).ref for r in args.dokumente]
            merged = fix.editor.merge(args.dokumente)
            gone = [r for r in refs if r != merged.ref]
            return fix.finish(f"{', '.join(refs)} sind jetzt {merged.ref}", [merged.nr],
                              [f"{', '.join(gone)}: aufgelöst (Nummern werden nie wieder vergeben)"])
