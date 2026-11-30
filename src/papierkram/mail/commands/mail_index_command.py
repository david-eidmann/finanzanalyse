"""papierkram mail index: read new mail from the Thunderbird mbox files into mail_index.db."""
from __future__ import annotations

import argparse

from ...cli.command import Command
from ..mail_context import MailContext
from ..mail_index import MailIndex
from ..mail_indexer import MailIndexer


class MailIndexCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--rebuild", action="store_true",
                            help="Index verwerfen und alles neu lesen (dauert bei 10 GiB einige Minuten)")
        parser.add_argument("--reclassify", action="store_true",
                            help="nur die Finanz-Regeln neu anwenden, keine Postfächer lesen")
        parser.add_argument("--quiet", action="store_true", help="keine Zeile je Postfach")

    def run(self, args, ctx) -> int:
        mail = MailContext(ctx)
        out = ctx.output
        if args.rebuild:
            MailIndex.discard(ctx.data_dir.mail_index_path)
        finance = mail.finance_filter()
        with mail.open_index(create=True) as index:
            indexer = MailIndexer(index, finance, progress=None if args.quiet else (lambda t: out.line("  " + t)))
            if args.reclassify:
                n = indexer.reclassify()
                index.set_meta("rules_fingerprint", finance.rules.fingerprint)
                out.info(f"Gunnar, {n} Mails mit den Regeln aus {finance.rules.source} neu bewertet.")
                return 0
            profile = mail.profile()
            out.info(f"Gunnar, ich lese Thunderbird-Profil {profile.path} (nur lesend).")
            s = indexer.run(profile.mailbox_files())
        mib = f"{s.bytes_read / 1024 / 1024:,.0f}".replace(",", ".")
        out.info(f"Fertig in {s.seconds:.0f} s: {s.files} Postfächer ({s.files_unchanged} unverändert, "
                 f"{s.files_rewritten} neu geschrieben/komprimiert, {s.files_removed} entfernt), "
                 f"{mib} MiB gelesen.")
        out.info(f"{s.messages_new} neue Mails, {s.copies_known} weitere Kopien bekannter Mails, "
                 f"{s.flags_changed} Lösch-Markierungen geändert, {s.orphans_removed} verschwundene entfernt.")
        if s.reclassified:
            out.info(f"Regeldatei geändert: {s.reclassified} Mails neu bewertet.")
        if s.parse_errors:
            out.warn(f"{s.parse_errors} Mails waren nicht lesbar (im Index mit Fehlertext vermerkt, "
                     "'papierkram mail status' zählt sie).")
        return 0
