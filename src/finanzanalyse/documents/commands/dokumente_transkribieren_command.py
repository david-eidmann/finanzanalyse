"""finanz dokumente transkribieren <ref> [--modell ID] [--alles] [--api-erlauben] [--json]: transcribe an
archived document again. Replaces exactly the model-owned fields and keeps (and names) everything
changed by hand since; --alles replaces all. A nur_lokal document only with --api-erlauben."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..intake.retranscription import Retranscription


class DokumenteTranskribierenCommand(Command):
    def configure(self, parser):
        parser.add_argument("ref", help="id (mindestens 4 Zeichen) oder Dateiname")
        parser.add_argument("--modell", help="Modell (z. B. claude-opus-5-5 für Handschrift und schlechte Scans)")
        parser.add_argument("--alles", action="store_true", help="auch von Hand geänderte Felder ersetzen")
        parser.add_argument("--api-erlauben", action="store_true",
                            help="ein nur lokal abgelegtes Dokument (nur_lokal) doch an die API senden")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args, ctx) -> int:
        result = Retranscription(ctx, model=args.modell, replace_all=args.alles,
                                 allow_api=args.api_erlauben).run(args.ref)
        ctx.backup_if_due()
        if args.json:
            ctx.output.line(json.dumps(result.to_dict(), ensure_ascii=False, indent=1))
        else:
            ctx.output.lines(result.lines(), prefix="")
        return 0
