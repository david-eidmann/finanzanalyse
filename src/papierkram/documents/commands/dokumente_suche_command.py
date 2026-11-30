"""papierkram dokumente suche <text...> [--tag T]... [--mit-fassungen] [--json]: full text and tags; finds
nothing -> widens step by step and says which step hit (ArchiveSearch). Each paper once: a hit in a
version (Fassung) shows its main document; --mit-fassungen lists every file."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..archive.archive_search import ArchiveSearch
from ..archive.archive_session import ArchiveSession


class DokumenteSucheCommand(Command):
    def configure(self, parser):
        parser.add_argument("text", nargs="*", help="Suchwörter (ein * am Ende: Wortanfang)")
        parser.add_argument("--tag", action="append", default=[],
                            help="Schlagwort (schließt die umfassten ein; mehrfach: alle müssen passen)")
        parser.add_argument("--mit-fassungen", action="store_true",
                            help="auch weitere Fassungen desselben Papiers zeigen (Scan neben Original)")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        session = ArchiveSession(ctx, quiet=args.json)
        search = ArchiveSearch(session.repo, session.catalog, with_versions=args.mit_fassungen)
        result = search.search(" ".join(args.text), args.tag)
        out = ctx.output
        if args.json:
            out.line(json.dumps(result.to_dict(), ensure_ascii=False, indent=1))
            return 0
        scope = f" (Schlagwort {'; '.join(result.filter_notes)})" if result.filter_notes else ""
        if not result.hits:
            out.info(f"Gunnar, nichts gefunden{scope}, auch nicht ausgeweitet.")
            return 0
        out.info(f"Gunnar, {len(result.hits)} Treffer{scope} - Stufe {result.step}: {result.step_label}:")
        for hit in result.hits:
            out.line(f"  {hit.document.line()}")
            if hit.found_in:
                out.line(f"      (gefunden in der Fassung {hit.found_in[:8]})")
            if hit.snippet:
                out.line(f"      {' '.join(hit.snippet.split())}")
        return 0
