"""finanz backup run"""
from __future__ import annotations

from ...cli.command import Command


class BackupRunCommand(Command):
    def run(self, args, ctx) -> int:
        ctx.database  # opens and migrates, so the snapshot has the current schema
        result = ctx.backup.run()
        out = ctx.output
        for t in result.targets:
            if t.error:
                out.line(f"  {t.target}: FEHLER {t.error}")
            else:
                extra = f", {t.bank_files_uploaded} neue Bankdatei(en)" if t.target == "Cloud" else ""
                out.line(f"  {t.target}: {t.files_written} Datei(en) geschrieben, "
                         f"{t.files_removed} alte entfernt{extra} ({t.folder})")
        if result.ok:
            out.info(f"Gunnar, die Sicherung vom {result.when:%d.%m.%Y %H:%M} ist fertig.")
            return 0
        out.error("Die Sicherung ist nicht vollständig - siehe oben.")
        return 1
