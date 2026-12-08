"""papierkram karten unterschrift zeigen PERSON [--nr N] [--uebersicht ZIEL.png [--ersetzen]]: size and path of
the variants (never the picture on the terminal); --uebersicht writes an overview sheet with numbers to look
through (not below the data directory, not in a git-tracked place)."""
from __future__ import annotations

import argparse

from PIL import Image

from ...cli.command import Command
from ...core.atomic_writer import AtomicWriter
from ..card_store import CardStore
from ..private_output_path import PrivateOutputPath
from ..signature.contact_sheet import ContactSheet
from ..signature.signature_error import SignatureError
from ..signature.signature_store import SignatureStore


class KartenUnterschriftZeigenCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("person", metavar="PERSON", help="deine Personenkarte (Kürzel oder 'ich')")
        parser.add_argument("--nr", type=int, help="nur diese Unterschrift")
        parser.add_argument("--uebersicht", help="Kontaktbogen als PNG hierhin schreiben")
        parser.add_argument("--ersetzen", action="store_true", help="eine vorhandene Übersicht ersetzen")

    def run(self, args: argparse.Namespace, ctx) -> int:
        card = CardStore.of(ctx.data_dir).get(args.person)
        store = SignatureStore.of(ctx.data_dir)
        variants = [store.get(card, args.nr)] if args.nr is not None else store.variants(card)
        if not variants:
            raise SignatureError(f"{card.key} hat keine Unterschrift - anlegen mit 'papierkram karten unterschrift "
                                 "blatt' oder 'setzen'")
        for v in variants:
            ctx.output.line(f"  {v.describe()}  {store.image_path(card, v)}")
        if args.uebersicht:
            target = PrivateOutputPath(ctx.data_dir).check(args.uebersicht, replace=args.ersetzen, suffix=".png",
                                                           option="--uebersicht")
            items = []
            for v in variants:
                with Image.open(store.image_path(card, v)) as opened:
                    items.append((v, opened.convert("RGBA")))
            with AtomicWriter(target).temp_file() as tmp:
                ContactSheet().render(items).save(tmp, format="PNG")
            ctx.output.info(f"Gunnar, Übersicht mit {len(items)} Unterschrift(en): {target}")
        return 0
