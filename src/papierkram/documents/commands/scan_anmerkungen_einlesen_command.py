"""papierkram scan anmerkungen einlesen <datei> [--dry-run] [--json]: reads the file the review page downloaded
('Anmerkungen speichern'), checks it against the page cache (AnnotationFile, AnnotationImport) and keeps the
new marks in scan/anmerkungen.json with time and origin; rewrites the review page so it shows them. Unknown pages
and broken entries are reported. Reading the same file twice adds nothing. --dry-run: check only."""
from __future__ import annotations

import json
from pathlib import Path

from ...cli.command import Command
from ..scan.annotations.annotation_file import AnnotationFile
from ..scan.annotations.annotation_import import AnnotationImport
from ..scan.annotations.annotation_session import AnnotationSession
from ..scan.scan_error import ScanError


class ScanAnmerkungenEinlesenCommand(Command):
    def configure(self, parser):
        parser.add_argument("datei", help="die heruntergeladene Datei, z. B. "
                                          "%%USERPROFILE%%\\Downloads\\scan_anmerkungen_2026-12-08_2210.json")
        parser.add_argument("--dry-run", action="store_true", help="nur prüfen, nichts speichern")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args, ctx) -> int:
        path = Path(args.datei).expanduser()
        if not path.is_file():
            raise ScanError(f"Anmerkungen: Datei {path} gibt es nicht")
        with AnnotationSession(ctx, lock=not args.dry_run) as session:
            now = session.now()
            file = AnnotationFile.read(path, now)
            outcome = AnnotationImport(session.places, session.stack_id).run(file, session.annotations, now)
            result = None if args.dry_run else session.finish()
            if args.json:
                data = dict(outcome.to_dict(), dry_run=args.dry_run,
                            neu=[dict(a.to_dict(), ort=session.targets.describe(a)) for a in outcome.new],
                            pruefseite=result.to_dict() if result else None)
                ctx.output.line(json.dumps(data, ensure_ascii=False, indent=2))
                return 0
            out = ctx.output
            verb = "würde einlesen" if args.dry_run else "eingelesen"
            out.info(f"Gunnar, {file.name}: {len(outcome.new)} neue Anmerkung(en) {verb}, {outcome.known} schon bekannt.")
            if outcome.repeated:
                out.line(f"  Diese Datei wurde schon am {outcome.repeated['eingelesen']} eingelesen.")
            for a in outcome.new:
                out.line("  " + session.targets.line(a))
            for note in outcome.notes:
                out.line(f"  Hinweis: {note}")
            for line in outcome.unknown + file.problems:
                out.warn(f"Gunnar, nicht eingelesen: {line}")
            if result is not None:
                out.line(f"  {result.line()}")
            if outcome.new:
                out.line("  Weiter: 'papierkram scan anmerkungen plan' zeigt die Schritte.")
            return 0
