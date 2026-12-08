"""papierkram karten unterschrift liste PERSON [--json]: the stored variants of Gunnar's signature."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..card_store import CardStore
from ..signature.signature_store import SignatureStore


class KartenUnterschriftListeCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("person", metavar="PERSON", help="deine Personenkarte (Kürzel oder 'ich')")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        card = CardStore.of(ctx.data_dir).get(args.person)
        store = SignatureStore.of(ctx.data_dir)
        variants = store.variants(card)
        if args.json:
            ctx.output.line(json.dumps([v.as_json() for v in variants], ensure_ascii=False, indent=2))
            return 0
        for v in variants:
            ctx.output.line(f"  {v.describe()}")
        pens = {p: sum(v.pen == p and not v.unsure for v in variants) for p in ("kuli", "filzstift")}
        ctx.output.info(f"Gunnar, {len(variants)} Unterschrift(en) von {card.key} in {store.folder(card.key)}; "
                        f"sicher: {pens['kuli']} kuli, {pens['filzstift']} filzstift.")
        return 0
