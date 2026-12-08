"""papierkram karten suche [TEXT …] [--datei PFAD] [--json]: which cards a text names (CardSearch)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ...cli.command import Command
from ..card_error import CardError
from ..card_search import CardSearch
from ..card_store import CardStore


class KartenSucheCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("text", nargs="*", help="der Text (mehrere Wörter werden mit Leerzeichen verbunden)")
        parser.add_argument("--datei", help="Text aus dieser Datei (UTF-8, z. B. eine Mail oder Abschrift)")
        parser.add_argument("--json", action="store_true", help="Treffer als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        text = " ".join(args.text)
        if args.datei:
            path = Path(args.datei)
            try:
                text += "\n" + path.read_text(encoding="utf-8", errors="replace")
            except OSError as e:
                raise CardError(f"{path}: lässt sich nicht lesen ({e.strerror or e})") from None
        if not text.strip():
            raise CardError("kein Text - Text angeben oder --datei PFAD")
        matches = CardSearch(CardStore.of(ctx.data_dir).all()).find(text)
        if args.json:
            ctx.output.line(json.dumps([m.as_json() for m in matches], ensure_ascii=False, indent=2))
            return 0
        if not matches:
            ctx.output.info("Gunnar, keine Karte kommt im Text vor.")
            return 0
        for m in matches:
            flag = "  (mehrdeutig: passt auf mehrere Karten)" if m.ambiguous else ""
            ctx.output.line(f"  {m.card.key}  {m.card.schema.label}: {m.card.title()}  -  {m.strength}: "
                            f"{m.reason} ({m.found}){flag}")
        strong = sum(m.strength == "stark" for m in matches)
        ctx.output.info(f"Gunnar, {len(matches)} Karte(n) gefunden, {strong} davon sicher.")
        return 0
