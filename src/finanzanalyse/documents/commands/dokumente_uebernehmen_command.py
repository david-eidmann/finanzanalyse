"""finanz dokumente uebernehmen [--lokal] [--modell ID] [--limit N] [--dry-run] [--json]: the one-off,
idempotent takeover of akten/<bereich>/<akte>/dokumente/* and akten/_unsortiert/* into the archive
(Akte and <art> preset, date and title of the scheme name as hints). The sources are never deleted;
a second run reports every file as "schon im Archiv"."""
from __future__ import annotations

from ...cli.command import Command
from ..akten_root import AktenRoot
from ..intake.intake import Intake
from ..intake.intake_output import IntakeOutput
from ..intake.takeover_scanner import TakeoverScanner


class DokumenteUebernehmenCommand(Command):
    def configure(self, parser):
        parser.add_argument("--lokal", action="store_true", help="nichts an die API senden (nur Textebene, nur_lokal)")
        parser.add_argument("--modell", help="Modell für die Transkription (Standard aus settings.toml [dokumente])")
        parser.add_argument("--limit", type=int, help="höchstens N Transkriptionen, der Rest wartet")
        parser.add_argument("--dry-run", action="store_true", help="nur prüfen: kein API-Aufruf, nichts geschrieben")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args, ctx) -> int:
        scanner = TakeoverScanner(AktenRoot.from_context(ctx), local=args.lokal)
        intake = Intake(ctx, model=args.modell, limit=args.limit, dry_run=args.dry_run, quiet=args.json)
        report = intake.run(scanner.sources(), scanner.notes)
        return IntakeOutput.finish(ctx, report, args.json,
                                   "Gunnar, unter akten/ liegen keine Dokumente mehr zum Übernehmen.")
