"""papierkram karten formular fuellen PDF --nach ZIEL.pdf [--vorlage NAME] [ROLLE=kuerzel …] [FELD=wert …]
[--unterschrift [--unterschrift-bei S,x,y,b[,h]] [--stift kuli|filzstift|alle] [--unterschrift-nr N]]
[--datum TT.MM.JJJJ] [--dry-run] [--ersetzen] [--json]: a filled copy of a form from the cards (FormFill). Signs
only with --unterschrift; the output says plainly whether the copy is signed."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..card_field import CardField
from ..card_store import CardStore
from ..forms.form_error import FormError
from ..forms.form_fill import FormFill
from ..forms.sign_request import SignRequest
from ..forms.form_templates import FormTemplates
from ..forms.signature_placement import SignaturePlacement
from ..private_output_path import PrivateOutputPath
from ..signature.signature_chooser import SignatureChooser
from ..signature.signature_store import SignatureStore


class KartenFormularFuellenCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("pdf", metavar="PDF", help="das Formular (bleibt unverändert)")
        parser.add_argument("werte", nargs="*", metavar="ROLLE=KUERZEL|FELD=WERT",
                            help="Rollen der Vorlage mit Kürzeln belegen; Felder setzen (Platzhalter {rolle.feld:format})")
        parser.add_argument("--nach", required=True, help="Ziel-PDF (nicht im Datenverzeichnis, nicht in git)")
        parser.add_argument("--vorlage", help="Name in regeln/formulare/ (ohne: die eine passende)")
        parser.add_argument("--unterschrift", action="store_true", help="deine Unterschrift einsetzen")
        parser.add_argument("--unterschrift-bei", help="SEITE,x,y,breite[,hoehe] in PDF-Punkten (statt der Vorlage)")
        parser.add_argument("--stift", default=SignatureChooser.DEFAULT_PEN, choices=SignatureChooser.PEN_CHOICES,
                            help="aus welchen Unterschriften zufällig gewählt wird (Voreinstellung kuli)")
        parser.add_argument("--unterschrift-nr", type=int, help="eine bestimmte Unterschrift (Nr.)")
        parser.add_argument("--datum", help="Datum des Formulars ({heute}), Voreinstellung heute")
        parser.add_argument("--dry-run", action="store_true", help="nur zeigen, nichts schreiben")
        parser.add_argument("--ersetzen", action="store_true", help="ein vorhandenes Ziel ersetzen")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        if not args.unterschrift and (args.unterschrift_bei or args.unterschrift_nr is not None):
            raise FormError("--unterschrift-bei und --unterschrift-nr gelten nur zusammen mit --unterschrift")
        sign = None
        if args.unterschrift:
            placement = SignaturePlacement.parse(args.unterschrift_bei) if args.unterschrift_bei else None
            sign = SignRequest(placement, args.stift, args.unterschrift_nr)
        day = None
        if args.datum:
            try:
                day = CardField("datum", "date", "").normalize(args.datum)
            except ValueError as e:
                raise FormError(f"--datum: {e}") from None
        store = CardStore.of(ctx.data_dir)
        fill = FormFill(store, FormTemplates.from_context(ctx), SignatureStore.of(ctx.data_dir),
                        PrivateOutputPath(ctx.data_dir))
        result = fill.run(args.pdf, args.nach, args.werte, args.vorlage, day, sign, args.dry_run, args.ersetzen)
        if args.json:
            ctx.output.line(json.dumps(result.as_json(), ensure_ascii=False, indent=2))
            return 0
        template = f"Vorlage {result.template.name}" if result.template else "ohne Vorlage"
        ctx.output.line(f"Formular {result.source.name}, {template}, Rollen: {result.roles}")
        width = max((len(c.field.name) for c in result.changes), default=0)
        for c in result.changes:
            if c.status in (c.NEW, c.CHANGED):
                what = f"{c.shown_old()} -> {c.shown_new()}" if c.status == c.CHANGED else c.shown_new()
            elif c.status == c.SAME:
                what = c.shown_new()
            else:
                what = c.shown_old() or ""
            note = f"  ({c.note})" if c.note else ""
            ctx.output.line(f"  {c.field.name:<{width}}  {c.status:<11}  {what}{note}")
        if result.signed:
            sig = (f"Nr. {result.variant.number} ({result.variant.pen}) von {result.signer}, "
                   f"{result.placement.describe()}")
            signed = f"würde UNTERSCHRIEBEN mit {sig}" if args.dry_run else f"UNTERSCHRIEBEN mit {sig}"
        else:
            signed = "NICHT unterschrieben"
        writes = sum(c.writes for c in result.changes)
        if args.dry_run:
            ctx.output.info(f"Gunnar, Vorschau: {writes} Feld(er) würden gesetzt, Ziel {result.target}; {signed}. "
                            "Nichts geschrieben.")
        else:
            ctx.output.info(f"Gunnar, {writes} Feld(er) gesetzt, Ergebnis: {result.target} - {signed}. "
                            "Das Original ist unverändert.")
        return 0
