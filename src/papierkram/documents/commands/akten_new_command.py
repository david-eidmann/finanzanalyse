"""papierkram akten new <bereich/akte> [--titel ...]: folder, akte.toml template, notizen.md."""
from __future__ import annotations

from ...cli.command import Command
from ..akte_creator import AkteCreator
from ..akten_index import AktenIndex


class AktenNewCommand(Command):
    def configure(self, parser):
        parser.add_argument("akte", help="<bereich>/<akte>, z. B. versicherung/hausrat_beispiel")
        parser.add_argument("--titel", help="Titel in akte.toml (Standard: aus dem Ordnernamen)")

    def run(self, args, ctx) -> int:
        index = AktenIndex(ctx)
        index.root.path.mkdir(parents=True, exist_ok=True)
        key, written = AkteCreator(index.root).create(args.akte, args.titel)
        ctx.output.info(f"Gunnar, Akte {key} angelegt: {', '.join(p.name for p in written)}. "
                        f"Bitte akte.toml ausfüllen; was fehlt, zeigt 'papierkram akten missing'. Dokumente dazu: "
                        f"'papierkram dokumente intake <Datei> --akte {key}'.")
        index.refresh()
        return 0
