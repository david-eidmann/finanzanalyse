"""papierkram karten unterschrift blatt PERSON DATEI [--seite N …] [--drehen GRAD] [--stift kuli|filzstift]
[--dry-run] [--json]: splits a scanned sheet with many signatures into single variants (SheetSplitter); pale
show-through and dots are left out and named, unsure ones are kept and marked."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..card_store import CardStore
from ..signature.page_picture import PagePicture
from ..signature.sheet_finding import SheetFinding
from ..signature.sheet_import import SheetImport
from ..signature.signature_store import SignatureStore


class KartenUnterschriftBlattCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("person", metavar="PERSON", help="deine Personenkarte (Kürzel oder 'ich')")
        parser.add_argument("datei", metavar="DATEI", help="gescanntes Blatt: PDF oder Bild")
        parser.add_argument("--seite", type=int, action="append", help="nur diese Seite(n) der PDF (mehrfach)")
        parser.add_argument("--drehen", type=int, default=0, choices=PagePicture.TURNS,
                            help="im Uhrzeigersinn drehen, bevor zerlegt wird (auf dem Kopf: 180)")
        parser.add_argument("--stift", choices=("kuli", "filzstift"), help="Stift aller Unterschriften (ohne: geschätzt)")
        parser.add_argument("--dry-run", action="store_true", help="nur zeigen, nichts anlegen")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        card = CardStore.of(ctx.data_dir).get(args.person)
        items = SheetImport(SignatureStore.of(ctx.data_dir)).sheet(card, args.datei, args.seite, args.drehen,
                                                                   args.stift, args.dry_run)
        if args.json:
            ctx.output.line(json.dumps({"vorschau": args.dry_run, "funde": [{
                "seite": i.finding.page, "art": i.finding.status, "stift": i.pen if i.finding.kept else None,
                "strichbreite_mm": i.finding.pen.width_mm if i.finding.pen else None,
                "farbe": i.finding.pen.colour if i.finding.pen else None, "unsicher": i.finding.unsure or None,
                "rechteck_px": list(i.finding.box), "nr": i.variant.number if i.variant else None}
                for i in items]}, ensure_ascii=False, indent=2))
            return 0
        kept = [i for i in items if i.finding.kept]
        for i in kept:
            f = i.finding
            nr = f"Nr. {i.variant.number}" if i.variant else "(Vorschau)"
            size = f"{f.image.width} x {f.image.height} Pixel"
            flag = f"  UNSICHER: {f.unsure}" if f.unsure else ""
            page = f"Seite {f.page}, " if f.page else ""
            ctx.output.line(f"  {nr:<10} {i.pen:<10} {size:<20} {page}Strich {f.pen.width_mm:.2f} mm, "
                            f"{f.pen.colour}{flag}")
        pale = sum(i.finding.status == SheetFinding.PALE for i in items)
        dots = sum(i.finding.status == SheetFinding.DOT for i in items)
        left = f"; ausgelassen: {pale} blass (Durchscheinen, Schatten), {dots} Punkt(e)" if pale or dots else ""
        tail = " - Vorschau, nichts angelegt." if args.dry_run else (
            ". Durchsehen mit 'papierkram karten unterschrift zeigen " + card.key + " --uebersicht ZIEL.png'.")
        ctx.output.info(f"Gunnar, {len(kept)} Unterschrift(en) gefunden{left}{tail}")
        return 0
