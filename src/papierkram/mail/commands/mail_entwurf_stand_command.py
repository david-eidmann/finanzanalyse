"""papierkram mail entwurf stand [<nr>]: refresh the index and say whether a saved draft is unchanged, edited by
Gunnar, sent or gone - with only the changed sentences, never the whole text."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..drafts.draft_report import DraftReport
from ..drafts.draft_tools import DraftTools


class MailEntwurfStandCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("nr", nargs="?", type=int, help="Nummer im Entwurfsbuch (ohne: der letzte Entwurf)")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        tools = DraftTools(ctx)
        entry = tools.book.get(args.nr)
        check = tools.checker().check(entry)
        report = DraftReport()
        if args.json:
            ctx.output.line(json.dumps(report.to_dict(check), ensure_ascii=False, indent=1))
            return 0
        lines = report.lines(check)
        ctx.output.info(f"Gunnar, {lines[0]}")
        ctx.output.lines(lines[1:], prefix="")
        return 0
