"""papierkram mail checked: set the 'last checked' mark ('papierkram mail search --new' lists what is newer)."""
from __future__ import annotations

import argparse
from datetime import datetime

from ...cli.command import Command
from ..check_mark import CheckMark
from ..mail_context import MailContext
from ..mail_error import MailError


class MailCheckedCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--at", help="Zeitpunkt JJJJ-MM-TT[THH:MM:SS] statt jetzt")
        parser.add_argument("--show", action="store_true", help="nur anzeigen, nichts ändern")

    def run(self, args, ctx) -> int:
        with MailContext(ctx).open_index() as index:
            mark = CheckMark(index)
            if args.show:
                ctx.output.info(f"Gunnar, zuletzt geprüft: {mark.get() or 'nie'}.")
                return 0
            try:
                at = datetime.fromisoformat(args.at) if args.at else None
            except ValueError:
                raise MailError(f"--at {args.at!r}: JJJJ-MM-TT oder JJJJ-MM-TTTHH:MM:SS erwartet") from None
            value = mark.set(at)
        ctx.output.info(f"Gunnar, Mails sind als geprüft vermerkt bis {value}.")
        return 0
