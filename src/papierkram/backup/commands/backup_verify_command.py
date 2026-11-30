"""papierkram backup verify [--full]"""
from __future__ import annotations

import argparse

from ...cli.command import Command
from ..backup_verifier import BackupVerifier


class BackupVerifyCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--full", action="store_true",
                            help="auch jede gesicherte Bank- und Archivdatei entschlüsseln und vergleichen")

    def run(self, args, ctx) -> int:
        report = BackupVerifier(ctx.backup).verify(full=args.full)
        return ctx.output.report(report, "Gunnar, die Sicherungen sind lesbar und in Ordnung.",
                                 "Die Prüfung hat Probleme gefunden.")
