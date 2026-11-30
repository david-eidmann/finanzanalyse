"""The options every command that runs the intake shares ('dokumente intake', 'dokumente uebernehmen',
'dokumente mails'): --lokal --modell --limit --budget --parallel --dry-run --ausfuehrlich --json --nochmal -
defined once here, and the Intake built from them (progress lines only for a real run without
--json). add_boilerplate: --mit-beipack, for the commands that leave boilerplate out ('dokumente
intake' for folder walks, 'dokumente mails'), and the patterns that apply (None with the flag)."""
from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation

from .boilerplate_names import BoilerplateNames
from .intake import Intake
from .run_budget import RunBudget


class IntakeOptions:
    DEFAULT_PARALLEL = 3

    @classmethod
    def add(cls, parser) -> None:
        parser.add_argument("--lokal", action="store_true", help="nichts an die API senden (nur Textebene, nur_lokal)")
        parser.add_argument("--modell", help="Modell für die Transkription (Standard aus settings.toml [dokumente])")
        parser.add_argument("--limit", type=int, help="höchstens N Transkriptionen, der Rest wartet")
        parser.add_argument("--budget", type=cls.usd, metavar="USD",
                            help="Kostendeckel des Laufs in USD (Standard "
                                 f"{RunBudget.DEFAULT_USD} USD - jeder Lauf hat einen): gemessen plus Schätzung "
                                 "der nächsten Datei; danach wartet der Rest")
        parser.add_argument("--parallel", type=int, default=cls.DEFAULT_PARALLEL, metavar="N",
                            help=f"gleichzeitige API-Aufrufe, 1 bis {Intake.MAX_PARALLEL} "
                                 f"(Standard {cls.DEFAULT_PARALLEL})")
        parser.add_argument("--dry-run", action="store_true",
                            help="Vorschau: nichts gesendet, nichts abgelegt (nur die Liste 'nicht aufgenommen' "
                                 "wird aufgefrischt); Seiten und geschätzte Kosten")
        parser.add_argument("--ausfuehrlich", action="store_true",
                            help="auch bei mehr als 40 Dateien eine Zeile je Datei")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")
        parser.add_argument("--nochmal", action="store_true",
                            help="Dateien, die nach einem bezahlten API-Aufruf gescheitert sind, doch erneut "
                                 "senden (kostet wieder)")

    @staticmethod
    def add_boilerplate(parser, where: str) -> None:
        parser.add_argument(BoilerplateNames.FLAG, dest="mit_beipack", action="store_true",
                            help=f"{BoilerplateNames.LABEL} ({where}) in diesem Lauf doch mitnehmen "
                                 "(Muster: [beipack] in regeln/archivquellen.toml)")

    @staticmethod
    def boilerplate(intake: Intake, args) -> BoilerplateNames | None:
        """the patterns of this run: None with --mit-beipack"""
        return None if args.mit_beipack else intake.rules.boilerplate

    @staticmethod
    def intake(ctx, args) -> Intake:
        progress = None if args.json or args.dry_run else ctx.output.line
        return Intake(ctx, model=args.modell, limit=args.limit, dry_run=args.dry_run, quiet=args.json,
                      budget=args.budget, parallel=args.parallel, progress=progress, retry_paid=args.nochmal)

    @staticmethod
    def usd(text: str) -> Decimal:
        try:
            value = Decimal(text.strip().replace(",", "."))
        except InvalidOperation:
            raise argparse.ArgumentTypeError(f"{text!r}: Betrag in USD erwartet, z. B. 25 oder 12,50") from None
        if not value.is_finite() or value < 0:
            raise argparse.ArgumentTypeError(f"{text!r}: 0 oder mehr USD erwartet")
        return value
