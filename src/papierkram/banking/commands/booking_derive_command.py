"""papierkram booking derive: recompute the derived banking tables of the existing database (loan
instalments, transfer links, booking decisions) - e.g. after an update, without re-importing."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..derived_tables import DerivedTables


class BookingDeriveCommand(Command):
    LABELS = {"interest:text": "Zinsen laut Verwendungszweck der Rate",
              "interest:interest_booking": "Zinsen = Zinsbuchung desselben Tages",
              "interest:difference": "Zinsen = Rate - Tilgung laut Text",
              "principal:text": "Tilgung laut Verwendungszweck der Rate",
              "principal:difference": "Tilgung = Rate - Zinsen"}

    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        applied, linked, loans = DerivedTables(ctx.database, ctx.data_dir).rebuild()
        if args.json:
            ctx.output.line(json.dumps({"loan": loans.to_dict(), "transfers_linked": linked,
                                        "decisions": {"merged": applied.merged, "acknowledged": applied.acknowledged,
                                                      "dormant": applied.dormant, "problems": applied.problems}},
                                       ensure_ascii=False, indent=2))
            return 0
        out = ctx.output
        out.info(f"Gunnar, Darlehensraten: {loans.instalments}, davon {loans.split} in Zinsen und Tilgung "
                 f"aufgeteilt (loan_payment neu berechnet).")
        if loans.sources:
            out.lines([f"{self.LABELS.get(key, key)}: {n}" for key, n in sorted(loans.sources.items())])
        for warning in loans.warnings():
            out.warn(warning)
        out.info(f"Umbuchungen neu verknüpft: {linked}. Entscheidungen: {applied.merged} Zusammenführung(en) "
                 f"angewandt, {applied.acknowledged} Bestätigung(en) aktiv, {applied.dormant} warten auf ihre Datei.")
        for problem in applied.problems:
            out.warn(problem)
        return 0
