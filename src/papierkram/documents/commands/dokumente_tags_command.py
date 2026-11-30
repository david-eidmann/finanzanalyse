"""papierkram dokumente tags [--json]: every tag of the catalogue and of the store with its number of
documents, known/neu and description. papierkram dokumente tags umbenennen <alt> <neu>: rename a tag
in all sidecars (merges spellings and duplicates)."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..archive.tag_key import TagKey
from ..archive.tag_service import TagService
from ..documents_error import DocumentsError


class DokumenteTagsCommand(Command):
    def configure(self, parser):
        parser.add_argument("aktion", nargs="?", choices=["umbenennen"],
                            help="umbenennen <alt> <neu>: in allen Begleitdateien ersetzen (führt zusammen)")
        parser.add_argument("namen", nargs="*", help="bei umbenennen: altes und neues Schlagwort")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        if args.aktion == "umbenennen":
            return self._rename(args, ctx)
        if args.namen:
            raise DocumentsError("Gunnar, Namen gibt es nur bei 'tags umbenennen <alt> <neu>'")
        session = ArchiveSession(ctx, quiet=args.json)
        spellings = session.repo.tag_spellings()
        rows = []
        for entry in session.catalog.entries():
            used = spellings.get(entry.key)
            rows.append({"name": entry.name, "schluessel": entry.key, "anzahl": sum(used.values()) if used else 0,
                         "bekannt": True, "beschreibung": entry.beschreibung,
                         "schreibweisen": sorted(used) if used else []})
        for key in sorted(k for k in spellings if session.catalog.get(k) is None):
            used = spellings[key]
            rows.append({"name": session.catalog.display(key, spellings), "schluessel": key,
                         "anzahl": sum(used.values()), "bekannt": False, "beschreibung": "",
                         "schreibweisen": sorted(used)})
        out = ctx.output
        if args.json:
            out.line(json.dumps(rows, ensure_ascii=False, indent=1))
            return 0
        new = sum(1 for r in rows if not r["bekannt"])
        out.info(f"Gunnar, {len(rows)} Schlagwörter ({new} neu, nicht in regeln/tags.toml):")
        width = max((len(r["name"]) for r in rows), default=4)
        for r in rows:
            mark = "neu" if not r["bekannt"] else "   "
            spell = [s for s in r["schreibweisen"] if s != r["name"]]
            extra = f"  (auch: {', '.join(spell)})" if spell else ""
            out.line(f"  {r['name']:<{width}}  {r['anzahl']:>4}  {mark}  {r['beschreibung']}{extra}")
        return 0

    def _rename(self, args, ctx) -> int:
        if len(args.namen) != 2:
            raise DocumentsError("Gunnar, bitte 'tags umbenennen <alt> <neu>' mit genau zwei Schlagwörtern")
        old, new = args.namen
        session = ArchiveSession(ctx)
        change = TagService(session.store, session.catalog, session.repo.tag_spellings()).rename(old, new)
        session.refresh()
        out = ctx.output
        out.info(f"Gunnar, {old!r} -> {change.display!r}: {len(change.changed)} Begleitdatei(en) geändert.")
        for problem in change.skipped:
            out.warn(f"nicht geändert (lässt sich nicht lesen): {problem.line()}")
        entry = session.catalog.get(old)
        if entry is not None and TagKey.of(entry.name) != TagKey.of(new):
            out.warn(f"regeln/tags.toml nennt {entry.name!r} noch - dort bitte von Hand in {change.display!r} "
                     "umbenennen (sonst gilt es weiter als Katalog-Schlagwort).")
        return 0
