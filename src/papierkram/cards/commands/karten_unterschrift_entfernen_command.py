"""papierkram karten unterschrift entfernen PERSON [--nr N …] [--ja]: removes variants (without --nr: all); without
--ja only the preview. Earlier states stay in the cloud backup."""
from __future__ import annotations

import argparse

from ...cli.command import Command
from ..card_store import CardStore
from ..signature.signature_store import SignatureStore


class KartenUnterschriftEntfernenCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("person", metavar="PERSON", help="deine Personenkarte (Kürzel oder 'ich')")
        parser.add_argument("--nr", type=int, action="append", help="nur diese Nummer(n) (mehrfach); ohne: alle")
        parser.add_argument("--ja", action="store_true", help="wirklich entfernen (ohne: nur Vorschau)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        card = CardStore.of(ctx.data_dir).get(args.person)
        store = SignatureStore.of(ctx.data_dir)
        variants = [store.get(card, n) for n in args.nr] if args.nr else store.variants(card)
        if not args.ja:
            for v in variants:
                ctx.output.line(f"  {v.describe()}")
            numbers = "".join(f" --nr {v.number}" for v in variants) if args.nr else ""
            ctx.output.info(f"Gunnar, entfernt würden {len(variants)} Unterschrift(en) von {card.key}. Entfernen mit "
                            f"'papierkram karten unterschrift entfernen {card.key}{numbers} --ja'.")
            return 0
        gone = store.remove(card, args.nr)
        ctx.output.info(f"Gunnar, {len(gone)} Unterschrift(en) von {card.key} entfernt; frühere Stände bleiben in der "
                        "Cloud-Sicherung.")
        return 0
