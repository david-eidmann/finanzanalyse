"""papierkram booking merge <id> <id>: two bookings are one payment (docs/banking.md)."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..booking_resolver import BookingResolver


class BookingMergeCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("first", type=int, help="Id der einen Buchung (aus 'papierkram booking cases')")
        parser.add_argument("second", type=int, help="Id der anderen Buchung")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        resolver = BookingResolver(ctx.database, ctx.data_dir)
        outcome = resolver.merge(args.first, args.second)
        if args.json:
            ctx.output.line(json.dumps({"survivor": outcome.survivor, "removed": outcome.removed,
                                        "notes": outcome.notes, "problems": resolver.problems}, ensure_ascii=False))
            return 0
        ctx.output.info(f"Gunnar, Buchung {outcome.removed} ist in Buchung {outcome.survivor} aufgegangen "
                        "(Dateizeilen, Kategorien und Verknüpfungen übernommen). Die Entscheidung steht in state.toml "
                        "und gilt auch nach einem Neuaufbau.")
        ctx.output.lines(outcome.notes)
        for problem in resolver.problems:
            ctx.output.warn(problem)
        return 0
