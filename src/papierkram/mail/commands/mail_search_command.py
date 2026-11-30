"""papierkram mail search: filter the mail index; table or --json."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..check_mark import CheckMark
from ..hit_table import HitTable
from ..mail_context import MailContext
from ..mail_search import MailSearch
from ..search_query import SearchQuery


class MailSearchCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("text", nargs="*", help="Wörter, die alle vorkommen müssen (Betreff, Absender, "
                                                    "Anhangnamen, Text); Wort* = Wortanfang")
        parser.add_argument("--fts", help="eigener FTS5-Ausdruck, z. B. '\"DA-X 1818\" OR generali'")
        parser.add_argument("--from", dest="sender", help="Teil von Absenderadresse oder -name")
        parser.add_argument("--subject", help="Teil des Betreffs")
        parser.add_argument("--since", help="ab Datum JJJJ-MM-TT")
        parser.add_argument("--until", help="bis Datum JJJJ-MM-TT")
        parser.add_argument("--account", help="Teil des Kontonamens, z. B. web.de")
        parser.add_argument("--folder", help="Teil des Ordners, z. B. INBOX")
        parser.add_argument("--has-attachment", action="store_true", help="nur Mails mit Anhang")
        parser.add_argument("--type", dest="attachment_type", help="Anhangtyp, z. B. pdf")
        parser.add_argument("--finance", action="store_true", help="nur finanzrelevante Mails (Regeldatei)")
        parser.add_argument("--class", dest="finance_class", help="Finanzklasse, z. B. versicherung")
        parser.add_argument("--level", dest="finance_level", choices=("hoch", "mittel"))
        parser.add_argument("--new", action="store_true", help="nur neu seit 'papierkram mail checked'")
        parser.add_argument("--deleted", action="store_true", help="auch in Thunderbird gelöschte Mails")
        parser.add_argument("--limit", type=int, default=50, help="höchstens so viele Treffer (Standard 50)")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON (mit Anhängen und Grund)")

    def run(self, args, ctx) -> int:
        with MailContext(ctx).open_index() as index:
            query = SearchQuery(
                text=" ".join(args.text) or None, fts=args.fts, sender=args.sender, subject=args.subject,
                since=args.since, until=args.until, account=args.account, folder=args.folder,
                has_attachment=args.has_attachment, attachment_type=args.attachment_type,
                finance=args.finance, finance_class=args.finance_class, finance_level=args.finance_level,
                include_deleted=args.deleted, limit=args.limit)
            if args.new:
                mark = CheckMark(index)
                query.new_since = mark.require()
                query.new_window_from = mark.window_start(query.new_since)
            hits = MailSearch(index).search(query, with_attachments=args.json)
        if args.json:
            ctx.output.line(json.dumps([h.to_dict() for h in hits], ensure_ascii=False, indent=1))
            return 0
        if not hits:
            ctx.output.info("Gunnar, keine passende Mail gefunden.")
            return 0
        ctx.output.lines(HitTable().lines(hits), prefix="")
        more = " (Limit erreicht, --limit erhöhen)" if len(hits) >= args.limit else ""
        ctx.output.info(f"{len(hits)} Treffer{more}. Details: 'papierkram mail show <ID>'.")
        return 0
