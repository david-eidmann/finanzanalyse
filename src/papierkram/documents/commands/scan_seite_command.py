"""papierkram scan seite <ref> --nach D13 [--position N] | --neu | --leer | --sichtschutz | --inhalt |
--drehen GRAD: one page by hand (PlanEditor) - into a document (at position N, default the end), into a new
document, sorted out as empty / privacy pattern, taken back as content (then 'unklar' until it is put into a
document), or its rotation corrected (degrees clockwise). Saves the plan, rewrites the review page."""
from __future__ import annotations

from ...cli.command import Command
from ..scan.review.plan_fix import PlanFix
from ..scan.scan_error import ScanError


class ScanSeiteCommand(Command):
    def configure(self, parser):
        parser.add_argument("seite", help="die Seite, z. B. 12.5 (PDF 12, Seite 5)")
        what = parser.add_mutually_exclusive_group(required=True)
        what.add_argument("--nach", metavar="DOKUMENT", help="in dieses Dokument verschieben, z. B. D13")
        what.add_argument("--neu", action="store_true", help="als eigenes neues Dokument")
        what.add_argument("--leer", action="store_true", help="aussortieren: leer")
        what.add_argument("--sichtschutz", action="store_true", help="aussortieren: Sichtschutz-Muster")
        what.add_argument("--inhalt", action="store_true", help="zurückholen: die Seite hat Inhalt")
        what.add_argument("--drehen", type=int, metavar="GRAD", help="Drehung 0, 90, 180 oder 270 (im Uhrzeigersinn)")
        parser.add_argument("--position", type=int, metavar="N", help="mit --nach: an Stelle N (1 = vorne)")

    def run(self, args, ctx) -> int:
        if args.position is not None and not args.nach:
            raise ScanError("--position geht nur zusammen mit --nach D<Nr>")
        with PlanFix(ctx) as fix:
            page = fix.editor.page(args.seite)
            before = [d.nr for d in fix.plan.documents_of(page.hash)]
            notes = []
            if args.nach:
                document = fix.editor.move_page(page.ref, args.nach, position=args.position)
                done = f"Seite {page.ref} steht jetzt in {document.ref}"
                touched = before + [document.nr]
            elif args.neu:
                document = fix.editor.move_page(page.ref, new=True)
                done = f"Seite {page.ref} ist jetzt das neue Dokument {document.ref}"
                touched = before + [document.nr]
            elif args.drehen is not None:
                fix.editor.rotate(page.ref, args.drehen)
                done = f"Seite {page.ref} wird um {args.drehen}° gedreht"
                touched = before
            else:
                kind = "leer" if args.leer else "sichtschutz" if args.sichtschutz else "inhalt"
                fix.editor.mark(page.ref, kind)
                done = f"Seite {page.ref} ist von Hand '{kind}'"
                touched = before
                if kind == "inhalt" and not before:
                    notes.append(f"Sie zählt jetzt als unklar, bis du sie zuordnest: 'papierkram scan seite "
                                 f"{page.ref} --nach D<Nr>' oder '--neu'.")
            return fix.finish(done, touched, notes)
