"""papierkram dokumente transkribieren <ref> [--modell ID] [--alles] [--api-erlauben] [--json]: transcribe an
archived document again. Replaces exactly the model-owned fields and keeps (and names) everything
changed by hand since; --alles replaces all. A nur_lokal document only with --api-erlauben.
It rewrites a sidecar, so it holds the archive run lock (ArchiveRunLock)."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..intake.archive_run_lock import ArchiveRunLock
from ..intake.retranscription import Retranscription
from ..intake.retranscription_result import RetranscriptionResult
from ..transcription.errors import TranscriptionError


class DokumenteTranskribierenCommand(Command):
    def configure(self, parser):
        parser.add_argument("ref", help="id (mindestens 4 Zeichen) oder Dateiname")
        parser.add_argument("--modell", help="Modell (z. B. claude-opus-5-5 für Handschrift und schlechte Scans)")
        parser.add_argument("--alles", action="store_true", help="auch von Hand geänderte Felder ersetzen")
        parser.add_argument("--api-erlauben", action="store_true",
                            help="ein nur lokal abgelegtes Dokument (nur_lokal) doch an die API senden")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args, ctx) -> int:
        try:
            with ArchiveRunLock(ctx.data_dir, command="papierkram dokumente transkribieren"):
                result = Retranscription(ctx, model=args.modell, replace_all=args.alles,
                                         allow_api=args.api_erlauben).run(args.ref)
        except TranscriptionError as e:
            if e.usage is not None:     # a paid call whose answer is not used: its cost is shown all the same
                if args.json:
                    ctx.output.line(json.dumps({"fehler": str(e), **RetranscriptionResult.usage_dict(e.usage)},
                                               ensure_ascii=False, indent=1))
                else:
                    calls = f"der {e.usage.calls} fehlgeschlagenen Aufrufe" if e.usage.calls > 1 else                         "des fehlgeschlagenen Aufrufs"
                    ctx.output.line(f"Kosten {calls}: {e.usage.cost_text()}.")
            raise
        ctx.backup_if_due()
        if args.json:
            ctx.output.line(json.dumps(result.to_dict(), ensure_ascii=False, indent=1))
        else:
            ctx.output.lines(result.lines(), prefix="")
        return 0
