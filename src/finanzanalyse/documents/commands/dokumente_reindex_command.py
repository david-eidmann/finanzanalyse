"""finanz dokumente reindex [--pruefen] [--json]: rebuild the archive index from the sidecars and
list everything out of order (the run continues past problems)."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..archive.archive_index import ArchiveIndex
from ..archive.archive_problem import ArchiveProblem


class DokumenteReindexCommand(Command):
    def configure(self, parser):
        parser.add_argument("--pruefen", action="store_true",
                            help="zusätzlich jedes Original neu hashen und mit seiner id vergleichen")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        report = ArchiveIndex(ctx).rebuild(check_originals=args.pruefen)
        out = ctx.output
        if args.json:
            out.line(json.dumps(report.to_dict(), ensure_ascii=False, indent=1))
            return 0
        out.info(f"Gunnar, Dokumentenindex neu aufgebaut aus {ctx.data_dir.documents}: {report.summary()}.")
        if report.links_reattached:
            out.line(f"  {report.links_reattached} Buchungs-Verknüpfung(en) über den Inhalt nachgezogen")
        for kind, problems in report.by_kind().items():
            out.line(f"  {ArchiveProblem.KIND_LABELS[kind]} ({len(problems)}):")
            out.lines((p.line() for p in problems), prefix="    ")
        return 0
