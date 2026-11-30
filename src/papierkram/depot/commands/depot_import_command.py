"""papierkram depot import <file...>"""
from __future__ import annotations

from ...cli.command import Command
from ..depot_importer import DepotImporter


class DepotImportCommand(Command):
    def configure(self, parser):
        parser.add_argument("files", nargs="+", help="Depotübersicht-Export(e) (CSV, Ansicht 'Kompakt')")

    def run(self, args, ctx) -> int:
        importer = DepotImporter(ctx.database, ctx.data_dir)
        new = 0
        for name in args.files:
            result = importer.import_file(name)
            if result.is_new:
                new += 1
                ctx.output.info(f"Gunnar, {result.file_name}: Depot {result.depot_number}, Stand "
                                f"{result.exported_at.replace('T', ' ')}, {result.positions} Positionen importiert.")
            else:
                ctx.output.info(f"Gunnar, {result.file_name}: schon importiert, nichts geändert.")
        if new:
            ctx.backup_if_due()
        return 0
