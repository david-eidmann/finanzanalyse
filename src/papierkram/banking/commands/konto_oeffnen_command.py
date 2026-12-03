"""papierkram konto oeffnen <KONTO> [--bank BANK] [--json]: takes back 'konto schliessen' - the account counts
as open again ('papierkram status' waits for its files, the import takes bookings of any day)."""
from __future__ import annotations

import argparse
import dataclasses
import datetime
import json

from ...cli.command import Command
from ..account_closing import AccountClosing


class KontoOeffnenCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("konto", metavar="KONTO", help="Kontonummer (wie in 'papierkram status') oder IBAN")
        parser.add_argument("--bank", help="die Bank, wenn es die Kontonummer bei mehreren Banken gibt")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        change = AccountClosing(ctx.database, ctx.data_dir).reopen(args.konto, args.bank)
        if args.json:
            ctx.output.line(json.dumps(dataclasses.asdict(change), ensure_ascii=False))
            return 0
        if change.previous is None:
            ctx.output.info(f"Gunnar, {change.label} war nicht als geschlossen eingetragen - nichts geändert.")
        else:
            day = datetime.date.fromisoformat(change.previous).strftime("%d.%m.%Y")
            ctx.output.info(f"Gunnar, {change.label} gilt wieder als offen (war geschlossen am {day}).")
        return 0
