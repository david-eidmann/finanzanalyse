"""papierkram karten liste [--art person|konto] [--json]: every card with kuerzel and a short description."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..card_formatter import CardFormatter
from ..card_schema import CardSchema
from ..card_store import CardStore


class KartenListeCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--art", choices=[s.kind for s in CardSchema.all()], help="nur Personen oder nur Konten")
        parser.add_argument("--json", action="store_true", help="alle Felder als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        store = CardStore.of(ctx.data_dir)
        cards = [c for c in store.all() if args.art in (None, c.kind)]
        if args.json:
            ctx.output.line(json.dumps([c.as_json() for c in cards], ensure_ascii=False, indent=2))
            return 0
        if not cards:
            ctx.output.info(f"Gunnar, es gibt noch keine Karte (Ordner {store.root}) - anlegen mit "
                            "'papierkram karten neu person|konto KUERZEL feld=wert …' oder "
                            "'papierkram karten konten-abgleich'.")
            return 0
        width = max(len(c.key) for c in cards)
        for card in cards:
            iban = f"  {CardFormatter.iban(card.get('iban'), 'maskiert')}" if card.get("iban") else ""
            ctx.output.line(f"  {card.key:<{width}}  {card.schema.label:<6}  {card.title()}{iban}")
        persons = sum(c.kind == "person" for c in cards)
        ctx.output.info(f"Gunnar, {len(cards)} Karte(n): {persons} Person(en), {len(cards) - persons} Konto/Konten.")
        return 0
