"""papierkram akten missing [--akte <bereich/akte>] [--json] [--stichtag JJJJ-MM-TT]: the Fehlliste -
what is missing, why it is worth getting and where it probably is, most useful first. Items come
from every module's missing_providers.py (MissingProviderDiscovery)."""
from __future__ import annotations

import json

from ...cli.command import Command
from ...documents.akten_index import AktenIndex
from ..missing_context import MissingContext
from ..missing_list import MissingList
from ..missing_provider_discovery import MissingProviderDiscovery
from ..repository import ContractRepository


class AktenMissingCommand(Command):
    def configure(self, parser):
        parser.add_argument("--akte", help="nur diese Akte (<bereich>/<akte>)")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")
        parser.add_argument("--stichtag", help="beurteilen zu diesem Tag (JJJJ-MM-TT), Standard heute")

    def run(self, args, ctx) -> int:
        today = AktenIndex.parse_day(args.stichtag)
        AktenIndex(ctx).refresh(quiet=args.json)
        db = ctx.database
        context = MissingContext(db, today, tuple(ContractRepository(db).all()))
        items = MissingList(MissingProviderDiscovery().providers()).collect(context)
        if args.akte:
            items = [i for i in items if i.akte_key == args.akte.strip("/")]
        out = ctx.output
        if args.json:
            out.line(json.dumps([i.to_dict() for i in items], ensure_ascii=False, indent=1))
            return 0
        if not items:
            out.info("Gunnar, es fehlt nichts.")
            return 0
        out.info(f"Gunnar, es fehlen {len(items)} Dinge (wichtigstes zuerst):")
        for n, item in enumerate(items, 1):
            out.line(f"{n:>3}. [{item.akte_key or 'allgemein'}] {item.what}")
            out.line(f"       wozu: {item.why}")
            out.line(f"       wo:   {item.where}")
        return 0
