"""papierkram depot status [--depot NUMMER] [--json]"""
from __future__ import annotations

import json

from ...cli.command import Command
from ...core.errors import UserError
from ...core.money import Money
from ..depot_status_report import DepotStatusReport
from ..repository import DepotRepository


class DepotStatusCommand(Command):
    def configure(self, parser):
        parser.add_argument("--depot", help="Depotnummer (Standard: alle Depots)")
        parser.add_argument("--json", action="store_true", help="maschinenlesbar ausgeben")

    def run(self, args, ctx) -> int:
        repo = DepotRepository(ctx.database)
        accounts = repo.depots(args.depot)
        if not accounts:
            raise UserError("Kein Depotstand vorhanden - zuerst 'papierkram depot import <Datei>'"
                              + (f" (Depot {args.depot})" if args.depot else ""))
        reports = [DepotStatusReport(repo).build(a) for a in accounts]
        if args.json:
            ctx.output.line(json.dumps(reports, ensure_ascii=False, indent=2))
        else:
            for report in reports:
                self._render(report, ctx.output)
        return 0

    @staticmethod
    def _pct(value, sign: bool = True) -> str:
        if value is None:
            return "-"
        return f"{value:+.2f} %".replace(".", ",") if sign else f"{value:.1f} %".replace(".", ",")

    def _render(self, r: dict, out) -> None:
        eur = Money.format
        out.info(f"Depot {r['depot']} ({r['owner'] or '-'}), Stand {r['exported_at'].replace('T', ' ')}")
        out.info(f"{'WKN':8} {'Name':28} {'Stück':>12} {'Einstand':>13} {'Wert':>13} "
                 f"{'Gewinn':>13} {'%':>9} {'Anteil':>8}")
        for p in r["positions"]:
            out.info(f"{p['wkn']:8} {p['name'][:28]:28} {p['quantity'].replace('.', ','):>12} "
                     f"{eur(p['cost_value_cents']):>13} {eur(p['value_cents']):>13} {eur(p['gain_cents']):>13} "
                     f"{self._pct(p['gain_percent']):>9} {self._pct(p['share_percent'], sign=False):>8}")
        out.info(f"{'Summe':8} {'':28} {'':>12} {eur(r['cost_value_cents']):>13} {eur(r['total_value_cents']):>13} "
                 f"{eur(r['gain_cents']):>13} {self._pct(r['gain_percent']):>9}")
        out.info(f"Heute: {eur(r['today_change_cents'])}")
        prev = r["previous"]
        if prev is None:
            out.info("Kein früherer Stand zum Vergleich.")
            return
        out.info(f"Änderung gegenüber {prev['exported_at'].replace('T', ' ')}: {eur(prev['total_change_cents'])} "
                 f"({self._pct(prev['total_change_percent'])})")
        for c in prev["positions"]:
            qty = f"{c['quantity_before'] or '0'} -> {c['quantity_after'] or '0'}".replace(".", ",")
            out.info(f"  {c['wkn']:8} {c['name'][:28]:28} Stück {qty}, Wert {eur(c['value_change_cents'])}")
