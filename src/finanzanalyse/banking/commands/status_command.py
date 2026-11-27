"""finanz status: per account covered period, bookings, last import, gaps, reconciliation; files
waiting in the inbox."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..inbox_import import InboxImport
from ..status_service import StatusService


class StatusCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        statuses = StatusService(ctx.database).accounts()
        waiting = [p.name for p in InboxImport(ctx.data_dir).waiting()]
        if args.json:
            ctx.output.line(json.dumps({"accounts": [s.to_dict() for s in statuses], "inbox": waiting},
                                       ensure_ascii=False, indent=2))
            return 0
        if not statuses:
            ctx.output.info("Gunnar, noch keine Konten - zuerst 'finanz import <Datei>' oder 'finanz import --inbox'.")
        for status in statuses:
            ctx.output.lines(status.lines(), prefix="")
            ctx.output.line()
        if waiting:
            ctx.output.info(f"Im Eingang warten {len(waiting)} Datei(en): {', '.join(waiting)} "
                            "- 'finanz import --inbox'")
        else:
            ctx.output.info("Der Eingang (daten/inbox) ist leer.")
        problems = sum(1 for s in statuses if not s.reconciliation.ok)
        if problems:
            ctx.output.warn(f"Gunnar, bei {problems} Konto/Konten stimmt der Saldenabgleich nicht.")
        return 0
