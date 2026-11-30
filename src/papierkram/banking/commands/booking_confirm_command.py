"""papierkram booking confirm <id> [<id>]: one id - the booking is real although an export covering its
day does not list it; two ids - they are two different payments. The report stays quiet about it."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..booking_resolver import BookingResolver


class BookingConfirmCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("first", type=int, help="Id der Buchung (aus 'papierkram booking cases')")
        parser.add_argument("second", type=int, nargs="?",
                            help="Id einer zweiten Buchung: beide sind verschiedene Zahlungen")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        resolver = BookingResolver(ctx.database, ctx.data_dir)
        if args.second is None:
            files = resolver.confirm_real(args.first)
            text = (f"Gunnar, Buchung {args.first} gilt als echt, obwohl {', '.join(files)} sie nicht aufführt.")
            result = {"kind": "real", "transaction_id": args.first, "missing_in": files}
        else:
            resolver.confirm_distinct(args.first, args.second)
            text = f"Gunnar, Buchungen {args.first} und {args.second} gelten als zwei verschiedene Zahlungen."
            result = {"kind": "distinct", "transaction_ids": [args.first, args.second]}
        result["problems"] = resolver.problems
        if args.json:
            ctx.output.line(json.dumps(result, ensure_ascii=False))
            return 0
        ctx.output.info(text + " Gespeichert in state.toml, gilt auch nach einem Neuaufbau.")
        for problem in resolver.problems:
            ctx.output.warn(problem)
        return 0
