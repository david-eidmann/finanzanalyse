"""finanz dokumente fristen [--alle] [--stichtag D] [--json]: open deadlines, payments and things to
do from the archive, sorted by date, overdue marked. --alle also lists the closed ones
(tag erledigt / bezahlt)."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..archive.deadline_entry import DeadlineEntry
from ..archive.deadline_list import DeadlineList


class DokumenteFristenCommand(Command):
    def configure(self, parser):
        parser.add_argument("--alle", action="store_true", help="auch erledigte und bezahlte zeigen")
        parser.add_argument("--stichtag", help="überfällig gemessen an diesem Tag (JJJJ-MM-TT), Standard heute")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        today = ArchiveSession.parse_day(args.stichtag)
        session = ArchiveSession(ctx, quiet=args.json)
        entries = DeadlineList.of(session.repo.all(), today, include_closed=args.alle)
        out = ctx.output
        if args.json:
            out.line(json.dumps([e.to_dict() for e in entries], ensure_ascii=False, indent=1))
            return 0
        if not entries:
            out.info(f"Gunnar, im Archiv ist nichts offen (Stand {today:%d.%m.%Y}).")
            return 0
        overdue = sum(1 for e in entries if e.overdue)
        out.info(f"Gunnar, {len(entries)} Einträge (Stand {today:%d.%m.%Y})"
                 + (f", {overdue} überfällig" if overdue else "") + " - abhaken mit "
                 "'finanz dokumente tag add <id> erledigt' (Zahlung: bezahlt):")
        for e in entries:
            mark = "ÜBERFÄLLIG " if e.overdue else ("erledigt   " if e.closed else "           ")
            day = f"{e.date:%d.%m.%Y}" if e.date else "ohne Datum"
            label = DeadlineEntry.KIND_LABELS[e.kind]
            doc = e.document
            head = " - ".join(t for t in (doc.sender, doc.title) if t) or doc.original_name
            out.line(f"  {mark}{day:<10}  {label:<7}  {doc.sha256[:8]}  {head}: {e.text}")
        return 0
