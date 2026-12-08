"""papierkram karten unterschrift setzen PERSON (--bild DATEI | --aus-pdf PDF --seite N --bereich x0,y0,x1,y1)
[--drehen GRAD] [--stift kuli|filzstift]: one more variant of Gunnar's signature from a picture or a PDF area
(background transparent, trimmed). Only for the card with rolle 'ich'."""
from __future__ import annotations

import argparse

from ...cli.command import Command
from ..card_store import CardStore
from ..signature.page_picture import PagePicture
from ..signature.sheet_import import SheetImport
from ..signature.signature_error import SignatureError
from ..signature.signature_store import SignatureStore


class KartenUnterschriftSetzenCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("person", metavar="PERSON", help="deine Personenkarte (Kürzel oder 'ich')")
        parser.add_argument("--bild", help="Bild mit genau einer Unterschrift (PNG, JPEG, …)")
        parser.add_argument("--aus-pdf", help="PDF, aus der ein Bereich ausgeschnitten wird")
        parser.add_argument("--seite", type=int, default=1, help="Seite der PDF (ab 1)")
        parser.add_argument("--bereich", help="x0,y0,x1,y1 in PDF-Punkten, Ursprung unten links")
        parser.add_argument("--drehen", type=int, default=0, choices=PagePicture.TURNS,
                            help="im Uhrzeigersinn drehen, bevor ausgeschnitten wird")
        parser.add_argument("--stift", choices=("kuli", "filzstift", "unbekannt"), help="ohne: geschätzt")

    def run(self, args: argparse.Namespace, ctx) -> int:
        if bool(args.bild) == bool(args.aus_pdf):
            raise SignatureError("genau eins angeben: --bild DATEI oder --aus-pdf PDF --bereich x0,y0,x1,y1")
        area = None
        if args.aus_pdf:
            if not args.bereich:
                raise SignatureError("--aus-pdf braucht --bereich x0,y0,x1,y1 (PDF-Punkte, Ursprung unten links)")
            try:
                area = tuple(float(v) for v in args.bereich.split(","))
                if len(area) != 4:
                    raise ValueError
            except ValueError:
                raise SignatureError(f"--bereich {args.bereich!r}: erwartet x0,y0,x1,y1") from None
        card = CardStore.of(ctx.data_dir).get(args.person)
        store = SignatureStore.of(ctx.data_dir)
        source = args.bild or args.aus_pdf
        variant = SheetImport(store).single(card, source, page=args.seite if args.aus_pdf else None, area=area,
                                            turn=args.drehen, pen=args.stift)
        ctx.output.info(f"Gunnar, Unterschrift {variant.describe()} angelegt: {store.image_path(card, variant)}.")
        return 0
