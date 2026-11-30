"""papierkram backup key show [--public]"""
from __future__ import annotations

import argparse

from ...cli.command import Command
from ..age_cipher import AgeCipher


class BackupKeyShowCommand(Command):
    requires_init = False

    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--public", action="store_true", help="nur den öffentlichen Teil zeigen")

    def run(self, args, ctx) -> int:
        identity = ctx.key_store.require()
        recipient = AgeCipher(identity).recipient
        if args.public:
            ctx.output.line(recipient)
            return 0
        ctx.output.info("Gunnar, dein Sicherungsschlüssel (geheim, gehört in den Passwortmanager):")
        ctx.output.line(identity)
        ctx.output.info(f"Öffentlicher Teil: {recipient}")
        return 0
