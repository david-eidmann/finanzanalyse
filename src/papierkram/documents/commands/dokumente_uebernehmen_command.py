"""papierkram dokumente uebernehmen [--lokal] [--modell ID] [--limit N] [--budget USD] [--parallel N] [--dry-run]
[--ausfuehrlich] [--json]: the one-off, idempotent takeover of akten/<bereich>/<akte>/dokumente/* and
akten/_unsortiert/* into the archive (Akte and <art> preset, date and title of the scheme name as
hints). The sources are never deleted; a second run reports every file as "schon im Archiv". What
the scanner passes over goes to the list 'nicht aufgenommen' (TakeoverScanner.not_filed)."""
from __future__ import annotations

from ...cli.command import Command
from ..akten_root import AktenRoot
from ..intake.intake_options import IntakeOptions
from ..intake.intake_output import IntakeOutput
from ..intake.takeover_scanner import TakeoverScanner


class DokumenteUebernehmenCommand(Command):
    def configure(self, parser):
        IntakeOptions.add(parser)

    def run(self, args, ctx) -> int:
        scanner = TakeoverScanner(AktenRoot.from_context(ctx), local=args.lokal)
        intake = IntakeOptions.intake(ctx, args)
        with intake.run_lock():         # busy: stops before anything is collected (and lost)
            sources = scanner.sources()
            report = intake.run(sources, scanner.notes, left_out=scanner.not_filed)
        return IntakeOutput.finish(ctx, report, args.json,
                                   "Gunnar, unter akten/ liegen keine Dokumente mehr zum Übernehmen.", args.ausfuehrlich)
