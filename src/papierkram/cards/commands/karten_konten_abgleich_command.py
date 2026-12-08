"""papierkram karten konten-abgleich [--dry-run] [--json]: account cards from the database (AccountCardSync);
the database is only read."""
from __future__ import annotations

import argparse
import json

from ...banking.repository import BankingRepository
from ...cli.command import Command
from ..account_card_sync import AccountCardSync
from ..account_sync_item import AccountSyncItem
from ..card_store import CardStore


class KartenKontenAbgleichCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--dry-run", action="store_true", help="nur zeigen, nichts schreiben")
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        sync = AccountCardSync(CardStore.of(ctx.data_dir), BankingRepository(ctx.database))
        items = sync.run(dry_run=args.dry_run)
        orphans = sync.orphans()
        if args.json:
            ctx.output.line(json.dumps({"vorschau": args.dry_run, "konten": [i.as_json() for i in items],
                                        "ohne_konto": [c.key for c in orphans]}, ensure_ascii=False, indent=2))
            return 0
        for item in items:
            what = f": {', '.join(item.changed)}" if item.changed else ""
            ctx.output.line(f"  {item.status:<12}  {item.card.key}  ({item.label}){what}")
            for note in item.notes:
                ctx.output.line(f"      Hinweis: {note}")
        for card in orphans:
            ctx.output.line(f"  Achtung: Karte {card.key} nennt db_konto {card.get('db_konto')!r}, "
                            "das Konto gibt es in der Datenbank nicht")
        counts = {s: sum(i.status == s for i in items)
                  for s in (AccountSyncItem.NEW, AccountSyncItem.CHANGED, AccountSyncItem.UNCHANGED)}
        tail = " - Vorschau, nichts geschrieben." if args.dry_run else "."
        ctx.output.info(f"Gunnar, {len(items)} Konto/Konten der Datenbank: {counts['neu']} neu, "
                        f"{counts['geaendert']} geändert, {counts['unveraendert']} unverändert{tail}")
        return 0
