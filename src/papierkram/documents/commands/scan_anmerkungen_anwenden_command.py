"""papierkram scan anmerkungen anwenden [--nur KENNUNG ...] [--ja] [--json]: runs the steps of the open mechanical
marks through the plan editor (AnnotationPlanner on PlanFix's plan - the same calls as 'scan seite|trennen|
verbinden|trenner') and notes per mark 'umgesetzt' with the step run (or 'nichts zu tun'); 'ok' marks are ticked
off, conflicts and failed steps stay open. Without --ja only the preview (like 'plan'). No API call: the
'scan lauf' that renews header and filing of changed documents is named, not started."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..scan.annotations.annotation_planner import AnnotationPlanner
from ..scan.annotations.annotation_session import AnnotationSession
from ..scan.annotations.annotation_store import AnnotationStore
from ..scan.review.plan_fix import PlanFix
from ..scan.scan_error import ScanError


class ScanAnmerkungenAnwendenCommand(Command):
    def configure(self, parser):
        parser.add_argument("--nur", nargs="+", metavar="KENNUNG", help="nur diese Anmerkungen, z. B. A3 A7")
        parser.add_argument("--ja", action="store_true", help="wirklich ausführen (sonst nur die Vorschau)")
        parser.add_argument("--json", action="store_true", help="Vorschau als JSON (nur ohne --ja)")

    @staticmethod
    def chosen(store: AnnotationStore, ids) -> list:
        if not ids:
            return store.open()
        found = store.require(ids)
        closed = [a.id for a in found if not a.is_open]
        if closed:
            raise ScanError(f"Anmerkung(en) {', '.join(closed)} sind nicht mehr offen")
        return found

    def run(self, args, ctx) -> int:
        if args.json and args.ja:
            raise ScanError("--json gibt es nur für die Vorschau (ohne --ja); danach 'scan anmerkungen liste --alle --json'")
        if not args.ja:
            with AnnotationSession(ctx) as session:
                view = session.preview(self.chosen(session.annotations, args.nur))
                if args.json:
                    ctx.output.line(json.dumps(view.to_dict(), ensure_ascii=False, indent=2))
                    return 0
                ctx.output.info("Gunnar, Vorschau - noch nichts geändert:")
                ctx.output.lines(view.lines(), prefix="")
                ctx.output.line("Ausführen mit --ja.")
                return 0
        with PlanFix(ctx) as fix:
            path = fix.store.paths.annotations_file
            annotations = AnnotationStore.load(path)
            plan = AnnotationPlanner(fix.places, fix.plan).run(self.chosen(annotations, args.nur))
            now = AnnotationSession.now()
            for step in plan.steps:
                if step.settles:
                    for annotation_id in step.ids:
                        annotations.put(annotations.get(annotation_id).closed("umgesetzt", step.record(), now))
            for a in plan.checked:
                annotations.put(a.closed("umgesetzt", "geprüft, nichts zu tun", now))
            notes = [s.line() for s in plan.steps]
            notes += [f"Konflikt, bleibt offen: Seite {c['seite']}: {c['grund']} ({', '.join(c['kennungen'])})"
                      for c in plan.conflicts]
            if plan.for_agent:
                notes.append(f"{len(plan.for_agent)} Anmerkung(en) für den Agenten bleiben offen "
                             "('scan anmerkungen liste').")
            documents = [nr for s in plan.commands for nr in s.documents]
            failed = sum(1 for s in plan.steps if not s.settles)
            done = (f"{len(plan.commands)} Schritt(e) aus deinen Anmerkungen ausgeführt"
                    + (f", {failed} ging(en) nicht" if failed else ""))
            return fix.finish(done, documents, notes, after_save=lambda: annotations.save(path))
