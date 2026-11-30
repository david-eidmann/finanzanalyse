"""papierkram mail show <id>: headers, attachments and decoded text of one indexed mail."""
from __future__ import annotations

import argparse

from ...cli.command import Command
from ..mail_context import MailContext
from ..mail_search import MailSearch
from ..message_parser import MessageParser
from ..message_reader import MessageReader


class MailShowCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("id", type=int, help="ID aus 'papierkram mail search'")
        parser.add_argument("--max-chars", type=int, default=20_000, help="Text kürzen (0 = ganz)")

    def run(self, args, ctx) -> int:
        with MailContext(ctx).open_index() as index:
            hit = MailSearch(index).hit(args.id)
            raw = MessageReader(index).read(args.id)
        parsed = MessageParser().parse(raw, body_max_chars=None)
        out = ctx.output
        out.line(f"ID:       {hit.id}   ({hit.account}/{hit.folder}{', gelöscht' if hit.deleted else ''})")
        out.line(f"Datum:    {hit.date or '?'}")
        out.line(f"Von:      {parsed.from_name} <{parsed.from_addr}>" if parsed.from_name else f"Von:      {parsed.from_addr}")
        out.line(f"An:       {parsed.to}")
        out.line(f"Betreff:  {parsed.subject}")
        if hit.finance_class:
            out.line(f"Finanz:   {hit.finance_class}/{hit.finance_level} - {hit.finance_reason}"
                     + (f" - Signale: {hit.finance_signals}" if hit.finance_signals else ""))
        for a in parsed.attachments:
            size = f"{a.size:,}".replace(",", ".")
            out.line(f"Anhang {a.position}: {a.filename or '(ohne Namen)'} ({a.content_type}, {size} Bytes)")
        out.line("")
        text = parsed.body_text
        if args.max_chars and len(text) > args.max_chars:
            text = text[: args.max_chars] + f"\n[... gekürzt, {len(parsed.body_text) - args.max_chars} Zeichen mehr]"
        out.line(text or "(kein Text)")
        return 0
