"""finanz backup run"""
from __future__ import annotations

from ...cli.command import Command


class BackupRunCommand(Command):
    def run(self, args, ctx) -> int:
        ctx.database  # opens and migrates, so the snapshot has the current schema
        result = ctx.backup.run()
        out = ctx.output
        out.lines(t.describe() for t in result.targets)
        for warning in result.warnings:
            out.warn(warning)
        if result.ok:
            out.info(f"Gunnar, die Sicherung vom {result.when:%d.%m.%Y %H:%M} ist fertig.")
            return 0
        out.error("Die Sicherung ist nicht vollständig - siehe oben.")
        return 1
