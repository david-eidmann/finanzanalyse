"""papierkram dokumente einstufen [--dry-run] [--budget USD] [--parallel N] [--limit N] [--nochmal] [--modell ID]
[--tag T] [--seit DATUM] [--bis DATUM] [--ausfuehrlich] [--json]: wichtigkeit, kategorie and unterkategorie for the
documents already in the archive (ClassificationBackfill: one small pseudonymised text call per document that
may see the API, the estimate table of regeln/einstufung.toml for every other; hand-set values never change).
Real API calls: they cost money - only on Gunnar's word, --dry-run first."""
from __future__ import annotations

import datetime as dt
import json

from ...cli.command import Command
from ..archive.tag_key import TagKey
from ..classification.classification_backfill import ClassificationBackfill
from ..intake.intake_options import IntakeOptions


class DokumenteEinstufenCommand(Command):
    def configure(self, parser):
        parser.add_argument("--dry-run", action="store_true",
                            help="Vorschau: Zahlen und geschätzte Kosten, nichts gesendet, nichts geändert")
        parser.add_argument("--budget", type=IntakeOptions.usd, metavar="USD",
                            help="Kostendeckel des Laufs in USD (Standard 10)")
        parser.add_argument("--parallel", type=int, default=4, metavar="N",
                            help=f"gleichzeitige Aufrufe, 1 bis {ClassificationBackfill.MAX_PARALLEL} (Standard 4)")
        parser.add_argument("--limit", type=int, metavar="N", help="nur die N neuesten Dokumente mit Aufruf")
        parser.add_argument("--nochmal", action="store_true",
                            help="auch schon eingestufte Dokumente neu einstufen (von Hand Gesetztes bleibt)")
        parser.add_argument("--modell", metavar="ID",
                            help=f"Modell (Standard {ClassificationBackfill.DEFAULT_MODEL})")
        parser.add_argument("--tag", metavar="SCHLAGWORT", help="nur Dokumente mit diesem Schlagwort")
        parser.add_argument("--seit", type=dt.date.fromisoformat, metavar="JJJJ-MM-TT", help="Dokumentdatum ab")
        parser.add_argument("--bis", type=dt.date.fromisoformat, metavar="JJJJ-MM-TT", help="Dokumentdatum bis")
        parser.add_argument("--ausfuehrlich", action="store_true", help="jedes Dokument einzeln")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON")

    def run(self, args, ctx) -> int:
        backfill = ClassificationBackfill(
            ctx, model=args.modell, budget=args.budget, limit=args.limit, parallel=args.parallel,
            dry_run=args.dry_run, again=args.nochmal, tag=TagKey.of(args.tag) if args.tag else "",
            since=args.seit, until=args.bis, progress=None if args.json else ctx.output.line)
        report = backfill.run()
        if report.done or report.estimated_done:
            ctx.backup_if_due()
        if args.json:
            ctx.output.line(json.dumps(report.to_dict(), ensure_ascii=False, indent=1))
        else:
            ctx.output.lines(report.lines(args.ausfuehrlich), prefix="")
        return 1 if report.failed or report.stopped else 0
