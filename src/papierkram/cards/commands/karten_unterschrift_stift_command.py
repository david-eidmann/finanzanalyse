"""papierkram karten unterschrift stift PERSON --nr N kuli|filzstift|unbekannt [--sicher]: corrects the pen of a
variant (the random choice of 'formular fuellen' draws from the pen asked for); --sicher clears the 'unsure' mark."""
from __future__ import annotations

import argparse

from ...cli.command import Command
from ..card_store import CardStore
from ..signature.signature_store import SignatureStore
from ..signature.signature_variant import SignatureVariant


class KartenUnterschriftStiftCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("person", metavar="PERSON", help="deine Personenkarte (Kürzel oder 'ich')")
        parser.add_argument("--nr", type=int, required=True, help="Nummer der Unterschrift")
        parser.add_argument("stift", choices=SignatureVariant.PENS, help="kuli, filzstift oder unbekannt")
        parser.add_argument("--sicher", action="store_true",
                            help="die Markierung 'unsicher' aufheben (angesehen, ist eine einzelne Unterschrift)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        card = CardStore.of(ctx.data_dir).get(args.person)
        variant = SignatureStore.of(ctx.data_dir).set_pen(card, args.nr, args.stift, args.sicher)
        ctx.output.info(f"Gunnar, Unterschrift {variant.describe()}.")
        return 0
