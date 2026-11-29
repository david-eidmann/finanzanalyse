"""finanz dokumente liste [--tag T]... [--akte K] [--offen] [--json]: the archived documents, oldest
first; a tag filter includes the tags it umfasst."""
from __future__ import annotations

import datetime as dt
import json

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..archive.deadline_list import DeadlineList
from ..archive.tag_filter import TagFilter


class DokumenteListeCommand(Command):
    def configure(self, parser):
        parser.add_argument("--tag", action="append", default=[],
                            help="nur Dokumente mit diesem Schlagwort (mehrfach: alle müssen passen)")
        parser.add_argument("--akte", help="nur Dokumente dieser Akte (<bereich>/<akte>)")
        parser.add_argument("--offen", action="store_true",
                            help="nur Dokumente mit offener Frist, Zahlung oder offenem Handlungsbedarf")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        session = ArchiveSession(ctx, quiet=args.json)
        tags = TagFilter(session.catalog, args.tag)
        docs = session.repo.with_tags(tags.groups())
        if args.akte:
            akte = ArchiveSession.akte_key(args.akte)
            docs = [d for d in docs if akte in d.akten]
        if args.offen:
            today = dt.date.today()
            docs = [d for d in docs if any(not e.closed for e in DeadlineList.entries(d, today))]
        out = ctx.output
        if args.json:
            out.line(json.dumps([d.to_dict() for d in docs], ensure_ascii=False, indent=1))
            return 0
        scope = [f"Schlagwort {n}" for n in tags.notes()] + ([f"Akte {args.akte}"] if args.akte else []) \
            + (["offen"] if args.offen else [])
        suffix = f" ({'; '.join(scope)})" if scope else ""
        if not docs:
            out.info(f"Gunnar, kein Dokument im Archiv{suffix}.")
            return 0
        out.info(f"Gunnar, {len(docs)} Dokument(e){suffix}:")
        out.lines(d.line() for d in docs)
        return 0
