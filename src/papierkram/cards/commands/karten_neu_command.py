"""papierkram karten neu person|konto KUERZEL feld=wert …: a new card (CardAssignments for the syntax)."""
from __future__ import annotations

import argparse

from ...cli.command import Command
from ..card_assignments import CardAssignments
from ..card_editor import CardEditor
from ..card_schema import CardSchema
from ..card_store import CardStore


class KartenNeuCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("art", choices=[s.kind for s in CardSchema.all()], help="person oder konto")
        parser.add_argument("kuerzel", metavar="KUERZEL", help="a-z, 0-9, '_' (wird der Dateiname), z. B. vater")
        parser.add_argument("werte", nargs="*", metavar="FELD=WERT",
                            help="Listenfelder mit Komma: inhaber=ich,ehefrau; leerer Wert lässt das Feld weg")

    def run(self, args: argparse.Namespace, ctx) -> int:
        changes = CardAssignments(CardSchema.of(args.art)).parse(args.werte)
        card = CardEditor(CardStore.of(ctx.data_dir)).create(args.art, args.kuerzel, changes)
        extras = list(card.extras())
        note = f" Zusatzfelder (nicht geprüft): {', '.join(extras)}." if extras else ""
        ctx.output.info(f"Gunnar, Karte {card.key} ({card.schema.label}) angelegt: {card.path}.{note}")
        return 0
