"""papierkram import <Dateien...> | --inbox: bank files into the database (docs/banking.md)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ...cli.command import Command
from ...core.errors import UserError
from ..import_service import ImportService
from ..inbox_import import InboxImport


class ImportCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("files", nargs="*", help="Bankdateien (CSV-Export oder PDF-Kontoauszug); werden kopiert, nie verändert")
        parser.add_argument("--inbox", action="store_true",
                            help="alle Dateien aus daten/inbox/ importieren und nach Erfolg dort entfernen")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        if bool(args.files) == bool(args.inbox):
            raise UserError("Gunnar, bitte entweder Dateien angeben oder --inbox (nicht beides, nicht keins)")
        service = ImportService(ctx.database, ctx.data_dir)
        if args.inbox:
            results = InboxImport(ctx.data_dir).run(service)
        else:
            results = [service.try_import(Path(f)) for f in args.files]
        imported = [r for r in results if r.status == r.IMPORTED]
        if imported:
            ctx.backup_if_due()
        if args.json:
            ctx.output.line(json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2))
        else:
            self._show(results, args.inbox, ctx.output)
        return 0 if all(r.ok for r in results) else 1

    @staticmethod
    def _show(results, inbox: bool, output) -> None:
        if not results:
            output.info("Gunnar, der Eingang (daten/inbox) ist leer." if inbox else "Gunnar, keine Datei angegeben.")
            return
        for r in results:
            output.lines(r.lines(), prefix="")
        new = sum(r.new for r in results)
        rejected = [r for r in results if not r.ok]
        skipped = [r for r in results if r.skipped]
        summary = f"Gunnar, {len(results)} Datei(en) verarbeitet, {new} neue Buchungen"
        if rejected:
            summary += f", {len(rejected)} abgelehnt" + (" (bleiben im Eingang)" if inbox else "")
        if skipped:
            summary += f", {len(skipped)} übersprungen (keine Bankdatei)" + (" (bleiben im Eingang)" if inbox else "")
        output.info(summary + ".")
