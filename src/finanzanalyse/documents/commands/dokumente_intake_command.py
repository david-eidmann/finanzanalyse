"""finanz dokumente intake [pfade…] [--akte K] [--tag T]… [--lokal] [--modell ID] [--limit N] [--dry-run]
[--json]: documents into the archive. Without paths: the drop zone daten/inbox/dokumente/ (to the
API) and its sub-folder lokal/ (never to the API); both are moved. Given paths are copied (unless
they lie in the drop zone or are a mail extract with its JSON: moved)."""
from __future__ import annotations

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..intake.intake import Intake
from ..intake.intake_output import IntakeOutput
from ..intake.intake_presets import IntakePresets
from ..intake.source_collector import SourceCollector


class DokumenteIntakeCommand(Command):
    def configure(self, parser):
        parser.add_argument("pfade", nargs="*", help="Dateien (Standard: alles im Eingang daten/inbox/dokumente/)")
        parser.add_argument("--akte", help="<bereich>/<akte>: jedes Dokument dieser Akte zuordnen")
        parser.add_argument("--tag", action="append", default=[], help="Schlagwort für jedes Dokument (mehrfach)")
        parser.add_argument("--lokal", action="store_true", help="nichts an die API senden (nur Textebene, nur_lokal)")
        parser.add_argument("--modell", help="Modell für die Transkription (Standard aus settings.toml [dokumente])")
        parser.add_argument("--limit", type=int, help="höchstens N Transkriptionen, der Rest wartet")
        parser.add_argument("--dry-run", action="store_true", help="nur prüfen: kein API-Aufruf, nichts geschrieben")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args, ctx) -> int:
        presets = IntakePresets(akten=(ArchiveSession.akte_key(args.akte),) if args.akte else (),
                                tags=tuple(args.tag))
        collector = SourceCollector(ctx.data_dir, presets, local=args.lokal)
        intake = Intake(ctx, model=args.modell, limit=args.limit, dry_run=args.dry_run, quiet=args.json)
        if args.pfade:
            sources = collector.files(args.pfade)
        else:
            if not args.dry_run:
                collector.ensure_zone()
            sources = collector.drop_zone()
        report = intake.run(sources, collector.notes)
        return IntakeOutput.finish(ctx, report, args.json,
                                   f"Gunnar, der Eingang {ctx.data_dir.documents_inbox} ist leer "
                                   "(Dateien für die API dorthin, vertrauliche nach lokal/).")
