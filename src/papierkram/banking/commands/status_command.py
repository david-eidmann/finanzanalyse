"""papierkram status: per account covered period, bookings, last import, gaps, reconciliation, closing day
or the hint that nothing came for long; files waiting in the inbox."""
from __future__ import annotations

import argparse
import json

from ...cli.command import Command
from ..inbox_contents import InboxContents
from ..inbox_import import InboxImport
from ..status_service import StatusService


class StatusCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON (für Agenten)")

    def run(self, args: argparse.Namespace, ctx) -> int:
        statuses = StatusService(ctx.database).accounts()
        waiting = InboxImport(ctx.data_dir).waiting()
        inbox = InboxContents.of(waiting)
        if args.json:
            ctx.output.line(json.dumps({"accounts": [s.to_dict() for s in statuses],
                                        "inbox": [p.name for p in waiting],
                                        "inbox_bank_files": list(inbox.bank_files),
                                        "inbox_documents": list(inbox.documents)},
                                       ensure_ascii=False, indent=2))
            return 0
        if not statuses:
            ctx.output.info("Gunnar, noch keine Konten - zuerst 'papierkram import <Datei>' oder 'papierkram import --inbox'.")
        for status in statuses:
            ctx.output.lines(status.lines(), prefix="")
            ctx.output.line()
        if inbox.bank_files:
            ctx.output.info(f"Im Eingang warten {len(inbox.bank_files)} Datei(en): {', '.join(inbox.bank_files)} "
                            "- 'papierkram import --inbox'")
        if inbox.documents:
            ctx.output.info(f"{len(inbox.documents)} Dokument(e) im Eingang, keine Bankdateien "
                            f"({', '.join(inbox.documents)}) - ins Dokumentenarchiv: 'papierkram dokumente intake "
                            "<Datei>' (oder nach inbox/dokumente/ verschieben)")
        if not waiting:
            ctx.output.info("Der Eingang (daten/inbox) ist leer.")
        unchecked = [s for s in statuses if s.reconciliation.state == s.reconciliation.UNCHECKED]
        if unchecked:
            ctx.output.info(f"Bei {len(unchecked)} Konto/Konten ist kein Saldenabgleich möglich (kein oder nur ein "
                            "Kontostand) - ihre Vollständigkeit ist nicht belegt.")
        silent = [s for s in statuses if s.silent_since]
        if silent:
            ctx.output.info(f"Bei {len(silent)} offenen Konto/Konten kommt seit Längerem nichts mehr (Hinweis oben) - "
                            "neue Exporte holen, oder ein geschlossenes Konto eintragen: 'papierkram konto schliessen "
                            "<Kontonummer> --am JJJJ-MM-TT'.")
        deviating = sum(1 for s in statuses if s.reconciliation.deviates)
        if deviating:
            ctx.output.warn(f"Gunnar, bei {deviating} Konto/Konten stimmt der Saldenabgleich nicht.")
        unconfirmed = sum(len(s.unconfirmed) for s in statuses)
        if unconfirmed:
            ctx.output.warn(f"Gunnar, {unconfirmed} Buchung(en) fehlen in einem Export, der ihren Tag abdeckt "
                            "(siehe ACHTUNG oben) - bitte prüfen, sie zählen sonst doppelt: 'papierkram booking cases' "
                            "zeigt die Belege und wie du entscheidest (zusammenführen oder als echt bestätigen).")
        return 0
