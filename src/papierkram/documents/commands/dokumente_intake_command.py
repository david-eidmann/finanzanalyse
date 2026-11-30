"""papierkram dokumente intake [pfade…] [--akte K] [--tag T]… [--ohne MUSTER]… [--mit-beipack] [--lokal] [--modell ID] [--limit N]
[--budget USD] [--parallel N] [--dry-run] [--ausfuehrlich] [--json]: documents into the archive.
Without paths: the drop zone daten/inbox/dokumente/ (to the API) and its sub-folder lokal/ (never to
the API); both are moved. Given files are copied (unless they lie in the drop zone or are a mail
extract with its JSON: moved). A given folder is walked (FolderSources): its document files are
copied, never moved, changed or deleted; --ohne and [ordner] ausschluss of regeln/archivquellen.toml
exclude folders and files; shop boilerplate ([beipack]: AGB, Widerruf, Datenschutz by file name) is
left out of a folder walk unless --mit-beipack - never a file given by name or the drop zone.
A ZIP archive is unpacked by the intake (ZipExpansion): --ohne and [ordner] ausschluss apply to its
members wherever it came from, the boilerplate names where its source applies them."""
from __future__ import annotations

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..intake.intake_options import IntakeOptions
from ..intake.intake_output import IntakeOutput
from ..intake.intake_presets import IntakePresets
from ..intake.source_collector import SourceCollector


class DokumenteIntakeCommand(Command):
    def configure(self, parser):
        parser.add_argument("pfade", nargs="*",
                            help="Dateien oder Ordner (Standard: alles im Eingang daten/inbox/dokumente/)")
        parser.add_argument("--akte", help="<bereich>/<akte>: jedes Dokument dieser Akte zuordnen")
        parser.add_argument("--tag", action="append", default=[], help="Schlagwort für jedes Dokument (mehrfach)")
        parser.add_argument("--ohne", action="append", default=[], metavar="MUSTER",
                            help="Ordner oder Dateien in Ordnern auslassen (Muster wie *_alt, mehrfach)")
        IntakeOptions.add_boilerplate(parser, "nur beim Durchlaufen von Ordnern")
        IntakeOptions.add(parser)

    def run(self, args, ctx) -> int:
        presets = IntakePresets(akten=(ArchiveSession.akte_key(args.akte),) if args.akte else (),
                                tags=tuple(args.tag))
        collector = SourceCollector(ctx.data_dir, presets, local=args.lokal, quick_inbox=ctx.quick_inbox)
        intake = IntakeOptions.intake(ctx, args)
        boilerplate = IntakeOptions.boilerplate(intake, args)
        with intake.run_lock():         # busy: stops before anything is collected (and lost)
            if args.pfade:
                sources = collector.paths(args.pfade, intake.rules, tuple(args.ohne), boilerplate)
            else:
                if not args.dry_run:
                    collector.ensure_zone()
                sources = collector.drop_zone()
            report = intake.run(sources, collector.notes, collector.boilerplate, collector.not_filed,
                                excluded=tuple(args.ohne), boilerplate_names=boilerplate)
        return IntakeOutput.finish(ctx, report, args.json,
                                   f"Gunnar, der Eingang {ctx.data_dir.documents_inbox} ist leer "
                                   "(Dateien für die API dorthin, vertrauliche nach lokal/).", args.ausfuehrlich)
