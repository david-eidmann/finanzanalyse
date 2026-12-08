"""papierkram karten setzen KUERZEL feld=wert …: change fields of a card; 'feld=' removes the field."""
from __future__ import annotations

import argparse

from ...cli.command import Command
from ..card_assignments import CardAssignments
from ..card_editor import CardEditor
from ..card_store import CardStore


class KartenSetzenCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("kuerzel", metavar="KUERZEL", help="Kürzel der Karte (oder die Rolle einer Person)")
        parser.add_argument("werte", nargs="+", metavar="FELD=WERT",
                            help="feld= löscht; Listenfelder mit Komma (ersetzen die Liste)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        store = CardStore.of(ctx.data_dir)
        card = store.get(args.kuerzel)
        changes = CardAssignments(card.schema).parse(args.werte)
        updated, changed = CardEditor(store).update(card.key, changes)
        if not changed:
            ctx.output.info(f"Gunnar, an der Karte {updated.key} ändert sich nichts.")
        else:
            ctx.output.info(f"Gunnar, Karte {updated.key} geändert: {', '.join(changed)}.")
        return 0
