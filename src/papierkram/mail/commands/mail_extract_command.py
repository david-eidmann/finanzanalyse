"""papierkram mail extract <id>...: write mails as .eml and/or their attachments, each with a JSON
sidecar, to <target>/<id>/ (default <data_dir>/inbox/mail/<id>/)."""
from __future__ import annotations

import argparse
from pathlib import Path

from ...cli.command import Command
from ..mail_context import MailContext
from ..mail_extractor import MailExtractor
from ..mail_search import MailSearch
from ..message_reader import MessageReader


class MailExtractCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("ids", type=int, nargs="+", help="IDs aus 'papierkram mail search'")
        parser.add_argument("--eml", action="store_true", help="nur die Mail als .eml")
        parser.add_argument("--attachments", action="store_true", help="nur die Anhänge")
        parser.add_argument("--type", dest="attachment_type", help="nur Anhänge dieses Typs, z. B. pdf")
        parser.add_argument("--target", help="Zielordner (darin je Mail ein Unterordner <ID>)")

    def run(self, args, ctx) -> int:
        both = not (args.eml or args.attachments)
        target = Path(args.target) if args.target else ctx.data_dir.inbox / "mail"
        total = 0
        with MailContext(ctx).open_index() as index:
            extractor = MailExtractor(MailSearch(index), MessageReader(index))
            for message_id in args.ids:
                files = extractor.extract(message_id, target, eml=both or args.eml,
                                          attachments=both or args.attachments,
                                          attachment_type=args.attachment_type)
                total += len(files)
                ctx.output.line(f"  {message_id}: " + (", ".join(f.name for f in files) or "nichts (kein passender Anhang)"))
        ctx.output.info(f"Gunnar, {total} Dateien (jeweils mit .json daneben) liegen in {target}.")
        return 0
