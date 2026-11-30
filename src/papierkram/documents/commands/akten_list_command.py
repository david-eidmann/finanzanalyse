"""papierkram akten list [--json] [--stichtag JJJJ-MM-TT]: Akten with status, deadlines (contract and open
document deadlines), current premium and number of archived documents (the index is refreshed first)."""
from __future__ import annotations

import json

from ...cli.command import Command
from ...contracts.contract_status import ContractStatus
from ...core.money import Money
from ..akte_listing import AkteListing
from ..akten_index import AktenIndex


class AktenListCommand(Command):
    def configure(self, parser):
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")
        parser.add_argument("--stichtag", help="Fristen ab diesem Tag (JJJJ-MM-TT), Standard heute")

    def run(self, args, ctx) -> int:
        today = AktenIndex.parse_day(args.stichtag)
        backlog = AktenIndex(ctx).refresh(quiet=args.json).backlog
        rows = AkteListing(ctx.database).rows(today, backlog)
        out = ctx.output
        if args.json:
            out.line(json.dumps([r.to_dict() for r in rows], ensure_ascii=False, indent=1))
            return 0
        if not rows:
            out.info("Gunnar, es gibt noch keine Akte - 'papierkram akten new <bereich>/<akte>' legt eine an.")
            return 0
        out.info(f"Gunnar, {len(rows)} Akten (Stand {today:%d.%m.%Y}):")
        width = max(len(r.record.akte_key) for r in rows)
        out.line(f"  {'Akte':<{width}}  {'Status':<9}  {'Dok':>3}  {'Beitrag':<22}  nächste Frist")
        for r in rows:
            status = ContractStatus.german(r.record.status) if r.record.has_toml else "ohne toml"
            first, *more = r.deadline_lines()
            out.line(f"  {r.record.akte_key:<{width}}  {status:<9}  {r.documents:>3}  {r.premium_text():<22}  {first}")
            indent = " " * (width + 2 + 9 + 2 + 3 + 2 + 22)
            nxt = r.next_premium(today)
            if nxt is not None:
                more.append(f"Beitrag ab {nxt.valid_from:%d.%m.%Y}: {Money.format(nxt.amount_cents)}")
            if r.legacy_pending:
                more.append(f"{r.legacy_pending} Datei(en) noch im alten Ordner dokumente/, nicht gezählt - "
                            f"'{backlog.COMMAND}'")
            for text in more:
                out.line(f"  {indent}  {text}")
        return 0
