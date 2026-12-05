"""The options of 'papierkram scan lauf' (defined once here: the command adds them, ScanRun reads them).
batch (--batch): reading, grouping and headers through the Message Batches API (ScanBatch); wait (--warten): stay
and poll until everything is done, only with batch."""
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
    batch: bool = False               # --batch
    wait: bool = False                # --warten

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
        parser.add_argument("--batch", action="store_true",
                            help="Lesen, Ordnen und Dokumentköpfe über die Batch-API senden (halber Preis, Ergebnis "
                                 "später, je Runde bis zu 24 h, meist unter 1 h): der Lauf reicht ein und endet, "
                                 "derselbe Befehl holt ab und macht weiter. Viele Runden: Lesen 2-3, Ordnen je "
                                 "Stapelteil ein Fenster pro Runde, Köpfe 1 - typisch 5-10 Runden insgesamt")
        parser.add_argument("--warten", action="store_true",
                            help="mit --batch: stehen bleiben, den Stand jede Minute zeigen und Runde für Runde "
                                 "weitermachen, bis alles fertig ist")

    @classmethod
    def of(cls, args) -> "ScanRunOptions":
        if not 1 <= args.parallel <= cls.MAX_PARALLEL:
            raise ScanError(f"--parallel {args.parallel}: 1 bis {cls.MAX_PARALLEL} erwartet")
        batch = bool(getattr(args, "batch", False))
        wait = bool(getattr(args, "warten", False))
        if wait and not batch:
            raise ScanError("--warten gibt es nur mit --batch")
        return cls(paths=tuple(args.pfade), dry_run=args.dry_run, until=args.bis,
                   budget=args.budget if args.budget is not None else RunBudget.DEFAULT_USD,
                   parallel=args.parallel, model=args.modell, thorough=args.gruendlich, local=args.lokal,
                   json=args.json, batch=batch, wait=wait)
