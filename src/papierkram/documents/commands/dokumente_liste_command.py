"""papierkram dokumente liste [--tag T]... [--akte K] [--bereich KÜRZEL] [--bereich-offen] [--offen]
[--mit-fassungen] [--wichtig-ab N] [--kategorie HAUPT[/UNTER]] [--nach-wichtigkeit] [--json]: the archived papers, oldest first;
--wichtig-ab / --kategorie filter by the classification (ClassificationDisplay), --nach-wichtigkeit sorts the
most important first, the line of a classified paper ends with ' W8'; a tag filter includes the tags it umfasst;
--bereich: papers with a file of this chunk label (case-insensitive), --bereich-offen: papers with a file
whose separator slip is not scanned yet (PaperFilter). Each paper once: a version (Fassung)
is left out, its main document carries '(+N Fassung/en)' and stands for the whole paper - tags, Akten
and open entries of any of its files count (DeadlineList); --mit-fassungen lists and filters every
file on its own."""
from __future__ import annotations

import datetime as dt
import json

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..archive.deadline_list import DeadlineList
from ..archive.paper_filter import PaperFilter
from ..archive.tag_filter import TagFilter
from .classification_display import ClassificationDisplay


class DokumenteListeCommand(Command):
    def configure(self, parser):
        parser.add_argument("--tag", action="append", default=[],
                            help="nur Dokumente mit diesem Schlagwort (mehrfach: alle müssen passen)")
        parser.add_argument("--akte", help="nur Dokumente dieser Akte (<bereich>/<akte>)")
        parser.add_argument("--bereich", metavar="KÜRZEL",
                            help="nur Papiere aus diesem Bereich (Kürzel des Trennzettels, z. B. V1)")
        parser.add_argument("--bereich-offen", action="store_true",
                            help="nur Papiere, deren Trennzettel noch nicht gescannt ist")
        parser.add_argument("--offen", action="store_true",
                            help="nur Dokumente mit offener Frist, Zahlung oder offenem Handlungsbedarf")
        parser.add_argument("--mit-fassungen", action="store_true",
                            help="auch weitere Fassungen desselben Papiers zeigen (Scan neben Original)")
        ClassificationDisplay.add_options(parser)
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        session = ArchiveSession(ctx, quiet=args.json)
        tags = TagFilter(session.catalog, args.tag)
        docs = session.repo.with_tags(tags.groups(), with_versions=args.mit_fassungen)
        if args.akte:
            akte = ArchiveSession.akte_key(args.akte)
            docs = [d for d in docs if akte in (d.akten if args.mit_fassungen else d.paper_akten)]
        chunk = PaperFilter(chunk=args.bereich or "", chunk_open=args.bereich_offen)
        narrow = ClassificationDisplay.paper_filter(args, session, chunk)
        if narrow:
            allowed = set(session.repo.paper_ids(narrow, with_versions=args.mit_fassungen))
            docs = [d for d in docs if d.sha256 in allowed]
        if args.offen:
            today = dt.date.today()
            entries = DeadlineList.own_entries if args.mit_fassungen else DeadlineList.entries
            docs = [d for d in docs if any(not e.closed for e in entries(d, today))]
        if args.nach_wichtigkeit:
            docs = ClassificationDisplay.by_importance(docs)
        out = ctx.output
        if args.json:
            out.line(json.dumps([d.to_dict() for d in docs], ensure_ascii=False, indent=1))
            return 0
        scope = [f"Schlagwort {n}" for n in tags.notes()] + ([f"Akte {args.akte}"] if args.akte else []) \
            + ([f"Bereich {chunk.chunk}"] if chunk.chunk else []) \
            + (["Bereich offen"] if args.bereich_offen else []) + (["offen"] if args.offen else []) \
            + ClassificationDisplay.scope(args)
        suffix = f" ({'; '.join(scope)})" if scope else ""
        if not docs:
            out.info(f"Gunnar, kein Dokument im Archiv{suffix}.")
            return 0
        out.info(f"Gunnar, {len(docs)} Dokument(e){suffix}:")
        out.lines(ClassificationDisplay.line(d) for d in docs)
        return 0
