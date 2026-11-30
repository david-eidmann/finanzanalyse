"""papierkram dokumente fristen [--alle] [--stichtag D] [--json]: open deadlines, payments and things to
do from the archive, sorted by date, overdue marked. --alle also lists the closed ones: ticked off
by Gunnar (tag erledigt / bezahlt) and those already long past when the document came in ('bei
Eingang verstrichen', DeadlineList.INTAKE_GRACE_DAYS). Each paper once: per kind the earliest open
entry of any of its files (main and versions); an entry carried by a version names that file - tick
it off there."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..archive.deadline_entry import DeadlineEntry
from ..archive.deadline_list import DeadlineList


class DokumenteFristenCommand(Command):
    def configure(self, parser):
        parser.add_argument("--alle", action="store_true",
                            help="auch erledigte, bezahlte und bei Eingang schon verstrichene zeigen")
        parser.add_argument("--stichtag", help="überfällig gemessen an diesem Tag (JJJJ-MM-TT), Standard heute")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        today = ArchiveSession.parse_day(args.stichtag)
        session = ArchiveSession(ctx, quiet=args.json)
        entries = DeadlineList.of(session.repo.dated_papers(), today, include_closed=args.alle)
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
                 "'papierkram dokumente tag add <id> erledigt' (Zahlung: bezahlt):")
        marks = {DeadlineEntry.OVERDUE: "ÜBERFÄLLIG", DeadlineEntry.DONE: "erledigt",
                 DeadlineEntry.LAPSED: "bei Eingang verstrichen", DeadlineEntry.OPEN: ""}
        width = max(len(marks[e.state]) for e in entries)
        for e in entries:
            mark = f"{marks[e.state]:<{width}} " if width else ""
            day = f"{e.date:%d.%m.%Y}" if e.date else "ohne Datum"
            label = DeadlineEntry.KIND_LABELS[e.kind]
            doc = e.document
            head = " - ".join(t for t in (doc.sender, doc.title) if t) or doc.original_name
            out.line(f"  {mark}{day:<10}  {label:<7}  {doc.sha256[:8]}  {head}{doc.versions_note()}: {e.text}")
        return 0
