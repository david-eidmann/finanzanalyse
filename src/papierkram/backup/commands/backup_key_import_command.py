"""papierkram backup key import [--replace]: read the key (AGE-SECRET-KEY-1...) from the console
without echo, or from stdin when it is piped, and store it in the Credential Manager."""
from __future__ import annotations

import argparse
import getpass
import sys

from ...cli.command import Command
from ...core.errors import BackupKeyError
from ..age_cipher import AgeCipher


class BackupKeyImportCommand(Command):
    requires_init = False

    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--replace", action="store_true",
                            help="einen anderen vorhandenen Schlüssel überschreiben")

    def run(self, args, ctx) -> int:
        if sys.stdin is not None and sys.stdin.isatty():
            text = getpass.getpass("Sicherungsschlüssel (AGE-SECRET-KEY-1...): ")
        else:
            text = sys.stdin.readline() if sys.stdin is not None else ""
        if not text.strip():
            raise BackupKeyError("Kein Schlüssel eingegeben")
        identity = ctx.key_store.import_identity(text, replace=args.replace)
        ctx.output.info(f"Gunnar, der Schlüssel ist übernommen (öffentlicher Teil "
                        f"{AgeCipher(identity).recipient}).")
        return 0
