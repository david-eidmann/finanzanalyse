"""papierkram scan anmerkungen plan [--json]: what 'anwenden' would do with the open marks - the steps of the plan
editor in the order they run (computed on a copy of the plan: exactly what 'anwenden --ja' does), conflicts, the
marks left for the agent. Changes nothing."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..scan.annotations.annotation_session import AnnotationSession


class ScanAnmerkungenPlanCommand(Command):
    def configure(self, parser):
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args, ctx) -> int:
        with AnnotationSession(ctx) as session:
            view = session.preview(session.annotations.open())
            if args.json:
                ctx.output.line(json.dumps(view.to_dict(), ensure_ascii=False, indent=2))
                return 0
            ctx.output.info(f"Gunnar, {len(session.annotations.open())} offene Anmerkung(en):")
            ctx.output.lines(view.lines(), prefix="")
            if view.plan.steps or view.plan.checked:
                ctx.output.line("Anwenden: 'papierkram scan anmerkungen anwenden --ja' (danach braucht es einen "
                                "'papierkram scan lauf' für Kopf und Ablage der geänderten Dokumente).")
            return 0
