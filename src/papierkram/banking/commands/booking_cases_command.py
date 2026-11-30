"""papierkram booking cases: the reported bookings that wait for Gunnar's decision, with their evidence."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..booking_case_text import BookingCaseText
from ..booking_cases import BookingCases


class BookingCasesCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        cases = BookingCases(ctx.database).cases()
        if args.json:
            ctx.output.line(json.dumps(cases, ensure_ascii=False, indent=2))
            return 0
        if not cases:
            ctx.output.info("Gunnar, keine offenen Fälle: keine Buchung fehlt in einem Export, der ihren Tag "
                            "abdeckt, und jede Buchungsgruppe ist durch eine Datei belegt.")
            return 0
        text = BookingCaseText()
        for case in cases:
            ctx.output.lines(text.lines(case), prefix="")
            ctx.output.line()
        ctx.output.info(f"Gunnar, {len(cases)} offene(r) Fall/Fälle. Eine Entscheidung gilt auch nach einem "
                        "Neuaufbau der Datenbank (gespeichert in state.toml).")
        return 0
