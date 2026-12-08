"""papierkram karten entfernen KUERZEL [--ja]: shows what would go; deletes the card file only with --ja, never
a person an account card still names as holder."""
from __future__ import annotations

import argparse

from ...cli.command import Command
from ..card_editor import CardEditor
from ..card_error import CardError
from ..card_store import CardStore


class KartenEntfernenCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("kuerzel", metavar="KUERZEL", help="Kürzel der Karte")
        parser.add_argument("--ja", action="store_true", help="wirklich löschen (ohne: nur Vorschau)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        store = CardStore.of(ctx.data_dir)
        card = store.find(args.kuerzel)
        if card is None:
            raise CardError(f"keine Karte mit dem Kürzel {args.kuerzel!r} - 'papierkram karten liste' zeigt alle")
        editor = CardEditor(store)
        if not args.ja:
            blocking = editor.holders_of(card)
            if blocking:
                raise CardError(f"die Person {card.key!r} ist Inhaber von {', '.join(c.key for c in blocking)} - "
                                "erst dort 'inhaber' ändern")
            ctx.output.info(f"Gunnar, entfernt würde die Karte {card.key} ({card.schema.label}: {card.title()}), "
                            f"Datei {card.path}. Löschen mit 'papierkram karten entfernen {card.key} --ja'.")
            return 0
        editor.remove(card)
        ctx.output.info(f"Gunnar, Karte {card.key} entfernt ({card.path}); frühere Stände bleiben in der "
                        "Cloud-Sicherung.")
        return 0
