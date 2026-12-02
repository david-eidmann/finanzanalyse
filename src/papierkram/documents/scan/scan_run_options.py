"""The options of 'papierkram scan lauf' (defined once here: the command adds them, ScanRun reads them)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from ..intake.intake_options import IntakeOptions
from ..intake.run_budget import RunBudget
from .scan_error import ScanError


@dataclass(frozen=True)
class ScanRunOptions:
    UNTIL = ("seiten", "gruppen")
    DEFAULT_PARALLEL = 4
    MAX_PARALLEL = 16

    paths: tuple[str, ...] = ()
    dry_run: bool = False
    until: str | None = None          # 'seiten' | 'gruppen' | None (everything that is built)
    budget: Decimal = RunBudget.DEFAULT_USD
    parallel: int = DEFAULT_PARALLEL
    model: str | None = None          # the header model ([dokumente] modell otherwise)
    thorough: bool = False            # --gruendlich
    local: bool = False               # --lokal
    json: bool = False

    @classmethod
    def add(cls, parser) -> None:
        parser.add_argument("pfade", nargs="*",
                            help="Scan-Stapel (Dateien) oder Ordner (Standard: der schnelle Eingang mit lokal/); "
                                 "angegebene Pfade werden kopiert, die Quelle bleibt")
        parser.add_argument("--dry-run", action="store_true",
                            help="Vorschau: lokal ansehen und Kosten schätzen - nichts kopiert, nichts gesendet")
        parser.add_argument("--bis", choices=cls.UNTIL,
                            help="seiten: nach dem Lesen der Seiten anhalten; gruppen: nach Gruppieren und Köpfen")
        parser.add_argument("--budget", type=IntakeOptions.usd, metavar="USD",
                            help=f"Kostendeckel des Laufs in USD (Standard {RunBudget.DEFAULT_USD} USD); "
                                 "ein neuer Lauf macht aus dem Cache weiter")
        parser.add_argument("--parallel", type=int, default=cls.DEFAULT_PARALLEL, metavar="N",
                            help=f"gleichzeitige API-Aufrufe, 1 bis {cls.MAX_PARALLEL} (Standard {cls.DEFAULT_PARALLEL})")
        parser.add_argument("--modell", help="Modell für die Dokumentköpfe (Standard aus settings.toml [dokumente])")
        parser.add_argument("--gruendlich", action="store_true",
                            help="jede nicht sicher leere Seite auch vom Lesemodell lesen lassen (zweite Meinung)")
        parser.add_argument("--lokal", action="store_true", help="nichts an die API senden (nur lokal aufnehmen)")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    @classmethod
    def of(cls, args) -> "ScanRunOptions":
        if not 1 <= args.parallel <= cls.MAX_PARALLEL:
            raise ScanError(f"--parallel {args.parallel}: 1 bis {cls.MAX_PARALLEL} erwartet")
        return cls(paths=tuple(args.pfade), dry_run=args.dry_run, until=args.bis,
                   budget=args.budget if args.budget is not None else RunBudget.DEFAULT_USD,
                   parallel=args.parallel, model=args.modell, thorough=args.gruendlich, local=args.lokal,
                   json=args.json)
