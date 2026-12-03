"""papierkram konto schliessen <KONTO> --am DATUM [--bank BANK] [--json]: the account was closed on that day;
'papierkram status' then no longer waits for its files and the import refuses bookings after that day."""
from __future__ import annotations

import argparse
import dataclasses
import datetime
import json

from ...cli.command import Command
from ..account_closing import AccountClosing


class KontoSchliessenCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("konto", metavar="KONTO", help="Kontonummer (wie in 'papierkram status') oder IBAN")
        parser.add_argument("--am", required=True, metavar="DATUM",
                            help="Tag der Schließung (JJJJ-MM-TT oder TT.MM.JJJJ), nicht vor der letzten Buchung")
        parser.add_argument("--bank", help="die Bank, wenn es die Kontonummer bei mehreren Banken gibt")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        closing = AccountClosing(ctx.database, ctx.data_dir)
        change = closing.close(args.konto, closing.parse_day(args.am), args.bank)
        if args.json:
            ctx.output.line(json.dumps(dataclasses.asdict(change), ensure_ascii=False))
            return 0
        before = "" if change.previous in (None, change.closed_on) else \
            f" (vorher: geschlossen am {self._d(change.previous)})"
        ctx.output.info(f"Gunnar, {change.label} gilt als geschlossen am {self._d(change.closed_on)}{before}. "
                        f"Zurücknehmen: 'papierkram konto oeffnen {args.konto}'.")
        return 0

    @staticmethod
    def _d(iso: str) -> str:
        return datetime.date.fromisoformat(iso).strftime("%d.%m.%Y")
