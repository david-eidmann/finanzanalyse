"""papierkram backup run [--adopt-cloud]

Does not open the database through ctx.database: that would apply pending migrations first, and
a failing migration would then block exactly the backup that protects against it. The snapshot
takes the database in whatever schema state it is (a migration takes its own safety copy)."""
from __future__ import annotations

import argparse

from ...cli.command import Command


class BackupRunCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--adopt-cloud", action="store_true",
                            help="den Cloud-Ordner bewusst als Sicherungsziel übernehmen, obwohl seine "
                                 "Kennung fehlt oder nicht passt (siehe docs/backup.md)")

    def run(self, args, ctx) -> int:
        result = ctx.backup.run(adopt_cloud=args.adopt_cloud)
        out = ctx.output
        out.lines(t.describe() for t in result.targets)
        for warning in result.warnings:
            out.warn(warning)
        if result.ok:
            out.info(f"Gunnar, die Sicherung vom {result.when:%d.%m.%Y %H:%M} ist fertig.")
            return 0
        out.error("Die Sicherung ist nicht vollständig - siehe oben.")
        return 1
