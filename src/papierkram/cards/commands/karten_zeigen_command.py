"""papierkram karten zeigen KUERZEL [--feld FELD [--format FORMAT]] [--json]: a whole card, or one value in the
spelling a form wants (CardFormatter) - only the value on stdout, ready to paste. KUERZEL may also be the rolle
of exactly one person ('vater')."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..card_formatter import CardFormatter
from ..card_store import CardStore


class KartenZeigenCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("kuerzel", metavar="KUERZEL", help="Kürzel der Karte oder die Rolle einer Person")
        parser.add_argument("--feld", help="nur dieses Feld (auch name, name_voll, name_komma, strasse_nr, "
                                           "land_kurz, anschrift_zeile, anschrift, inhaber_namen)")
        parser.add_argument("--format", help="Schreibweise: Datum iso|tt.mm.jjjj|ttmmjjjj, "
                                             "IBAN kompakt|gruppen|maskiert")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        store = CardStore.of(ctx.data_dir)
        cards = store.all()
        card = store.get(args.kuerzel)
        formatter = CardFormatter(cards)
        if args.format and not args.feld:
            ctx.output.error("--format gilt nur zusammen mit --feld")
            return 2
        if args.feld:
            value = formatter.value(card, args.feld, args.format)
            if args.json:
                ctx.output.line(json.dumps({"kuerzel": card.key, "feld": args.feld, "format": args.format,
                                            "wert": value}, ensure_ascii=False))
            else:
                ctx.output.line(value)
            return 0
        if args.json:
            data = card.as_json()
            data["abgeleitet"] = {n: formatter.derived(card, n) or None for n in CardFormatter.DERIVED[card.kind]}
            ctx.output.line(json.dumps(data, ensure_ascii=False, indent=2))
            return 0
        ctx.output.line(f"Karte {card.key} ({card.schema.label}, {card.path})")
        self._block(ctx, formatter, card, [n for n in card.known() if n != "kuerzel"])
        if card.extras():
            ctx.output.line("Zusatzfelder:")
            self._block(ctx, formatter, card, list(card.extras()))
        derived = [n for n in CardFormatter.DERIVED[card.kind] if formatter.derived(card, n)]
        if derived:
            ctx.output.line("Abgeleitet (--feld):")
            self._block(ctx, formatter, card, derived)
        return 0

    @staticmethod
    def _block(ctx, formatter: CardFormatter, card, names: list[str]) -> None:
        width = max(len(n) for n in names)
        for name in names:
            fmt = "gruppen" if formatter.formats(card, name) == CardFormatter.IBAN_FORMATS else None
            value = formatter.value(card, name, fmt).replace("\n", " / ")
            ctx.output.line(f"  {name:<{width}}  {value}")
