"""papierkram dokumente suche <text...> [--tag T]... [--bereich KÜRZEL] [--bereich-offen] [--mit-fassungen]
[--json]: full text and tags; finds nothing -> widens step by step and says which step hit (ArchiveSearch);
--bereich / --bereich-offen restrict every step (PaperFilter, as the list). Each paper once: a hit in a
version (Fassung) shows its main document; --mit-fassungen lists every file. --wichtig-ab N / --kategorie
HAUPT[/UNTER] restrict every step too (ClassificationDisplay), --nach-wichtigkeit re-sorts the hits, the most
important first; the line of a classified paper ends with ' W8'."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..archive.archive_search import ArchiveSearch
from ..archive.archive_session import ArchiveSession
from ..archive.paper_filter import PaperFilter
from .classification_display import ClassificationDisplay


class DokumenteSucheCommand(Command):
    def configure(self, parser):
        parser.add_argument("text", nargs="*", help="Suchwörter (ein * am Ende: Wortanfang)")
        parser.add_argument("--tag", action="append", default=[],
                            help="Schlagwort (schließt die umfassten ein; mehrfach: alle müssen passen)")
        parser.add_argument("--bereich", metavar="KÜRZEL",
                            help="nur Papiere aus diesem Bereich (Kürzel des Trennzettels, z. B. V1)")
        parser.add_argument("--bereich-offen", action="store_true",
                            help="nur Papiere, deren Trennzettel noch nicht gescannt ist")
        parser.add_argument("--mit-fassungen", action="store_true",
                            help="auch weitere Fassungen desselben Papiers zeigen (Scan neben Original)")
        ClassificationDisplay.add_options(parser)
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        session = ArchiveSession(ctx, quiet=args.json)
        search = ArchiveSearch(session.repo, session.catalog, with_versions=args.mit_fassungen)
        chunk = PaperFilter(chunk=args.bereich or "", chunk_open=args.bereich_offen)
        narrow = ClassificationDisplay.paper_filter(args, session, chunk)
        if narrow:
            among = set(session.repo.paper_ids(narrow, with_versions=args.mit_fassungen))
            ranking = search.rank(" ".join(args.text), args.tag, among)
            ranking.result.hits = search.hits(ranking.ranked, ranking.expression)
            result = ranking.result
        else:
            result = search.search(" ".join(args.text), args.tag)
        if args.nach_wichtigkeit:
            result.hits = ClassificationDisplay.by_importance(result.hits, lambda hit: hit.document)
        out = ctx.output
        if args.json:
            out.line(json.dumps(result.to_dict(), ensure_ascii=False, indent=1))
            return 0
        notes = [f"Schlagwort {'; '.join(result.filter_notes)}"] if result.filter_notes else []
        notes += ([f"Bereich {chunk.chunk}"] if chunk.chunk else []) + (["Bereich offen"] if chunk.chunk_open else []) \
            + ClassificationDisplay.scope(args)
        scope = f" ({', '.join(notes)})" if notes else ""
        if not result.hits:
            out.info(f"Gunnar, nichts gefunden{scope}, auch nicht ausgeweitet.")
            return 0
        out.info(f"Gunnar, {len(result.hits)} Treffer{scope} - Stufe {result.step}: {result.step_label}:")
        for hit in result.hits:
            out.line(f"  {ClassificationDisplay.line(hit.document)}")
            if hit.found_in:
                out.line(f"      (gefunden in der Fassung {hit.found_in[:8]})")
            if hit.snippet:
                out.line(f"      {' '.join(hit.snippet.split())}")
        return 0
