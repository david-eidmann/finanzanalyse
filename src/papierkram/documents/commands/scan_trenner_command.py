"""papierkram scan trenner <ref> <kürzel> [text]: the label of a separator slip by hand (PlanEditor.
label_separator) - the page counts as separator from now on. The documents of its chunk take the label at the
next 'scan lauf' (stage 'bereich'). Saves the plan, rewrites the review page."""
from __future__ import annotations

from ...cli.command import Command
from ..scan.grouping.page_accounting import PageAccounting
from ..scan.review.plan_fix import PlanFix


class ScanTrennerCommand(Command):
    def configure(self, parser):
        parser.add_argument("seite", help="eine Seite des Trennblatts, z. B. 9.2")
        parser.add_argument("kuerzel", metavar="KÜRZEL", help="das Kürzel, z. B. V1")
        parser.add_argument("text", nargs="?", default="", help='der Text des Trennblatts, z. B. "Vogler Ordner"')

    def run(self, args, ctx) -> int:
        with PlanFix(ctx) as fix:
            separator = fix.editor.label_separator(args.seite, args.kuerzel, args.text)
            accounting = PageAccounting(fix.places, fix.plan, separator_mode=fix.settings.separator_side)
            documents = [d.nr for d in fix.plan.documents
                         if accounting.chunks.label(d.nr).separator == separator.page]
            page = fix.editor.page(args.seite).ref
            text = f" \"{separator.text}\"" if separator.text else ""
            notes = (["Die Prüfseite zeigt das neue Kürzel schon; in den abgelegten Dokumenten dieses Bereichs "
                      "steht es erst nach dem nächsten 'papierkram scan lauf'."] if documents
                     else ["Zu diesem Trennblatt gehört noch kein Dokument."])
            return fix.finish(f"Trennblatt {page} heißt jetzt {separator.code}{text}", documents, notes)
