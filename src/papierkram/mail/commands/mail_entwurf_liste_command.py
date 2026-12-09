"""papierkram mail entwurf liste: the drafts book with each draft's state as of its last check (no new check), then
the old drafts in the drafts folders of the book's accounts from the refreshed index (OldDraftSearch).
--json: {"entwuerfe": [...], "alte_entwuerfe": [...], "alte_ab_tagen": N}."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..drafts.draft_report import DraftReport
from ..drafts.draft_tools import DraftTools


class MailEntwurfListeCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        tools = DraftTools(ctx)
        entries = tools.book.entries()
        old = tools.old_drafts()
        report = DraftReport()
        if args.json:
            ctx.output.line(json.dumps({"entwuerfe": [report.list_dict(e) for e in entries],
                                        "alte_entwuerfe": [d.to_dict() for d in old],
                                        "alte_ab_tagen": tools.old_draft_days}, ensure_ascii=False, indent=1))
            return 0
        if not entries:
            ctx.output.info("Gunnar, das Entwurfsbuch ist leer.")
            return 0
        ctx.output.lines([report.list_line(e) for e in entries], prefix="")
        ctx.output.info(f"{len(entries)} Entwürfe; den Zustand frischt 'papierkram mail entwurf stand <nr>' auf.")
        ctx.output.lines(report.old_block(old, tools.old_draft_days), prefix="")
        return 0
