"""papierkram karten umbenennen ALT NEU [--dry-run]: a new kuerzel for a card (CardRenamer) - file, kuerzel, the
inhaber entries naming a person, the signature folder."""
from __future__ import annotations

import argparse

from ...cli.command import Command
from ..card_renamer import CardRenamer
from ..card_store import CardStore
from ..signature.signature_store import SignatureStore


class KartenUmbenennenCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("alt", metavar="ALT", help="bisheriges Kürzel (oder die Rolle einer Person)")
        parser.add_argument("neu", metavar="NEU", help="neues Kürzel: a-z, 0-9, '_'")
        parser.add_argument("--dry-run", action="store_true", help="nur zeigen, nichts ändern")

    def run(self, args: argparse.Namespace, ctx) -> int:
        store = CardStore.of(ctx.data_dir)
        renamer = CardRenamer(store, SignatureStore.of(ctx.data_dir))
        rename = renamer.plan(args.alt, args.neu)
        parts = [f"Datei {rename.new.path.name}"]
        if rename.holders:
            parts.append(f"Inhaber in {', '.join(c.key for c in rename.holders)}")
        if rename.signatures_moved:
            parts.append("Unterschriften-Ordner")
        if args.dry_run:
            ctx.output.info(f"Gunnar, {rename.old.key} würde {rename.new.key}: {', '.join(parts)} - Vorschau, nichts "
                            "geändert.")
            return 0
        renamer.apply(rename)
        ctx.output.info(f"Gunnar, Karte {rename.old.key} heißt jetzt {rename.new.key}: {', '.join(parts)}.")
        return 0
