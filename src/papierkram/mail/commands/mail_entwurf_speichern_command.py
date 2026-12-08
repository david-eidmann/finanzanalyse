"""papierkram mail entwurf speichern: a mail draft into Thunderbird's drafts folder (compose window, save, close),
entered in the drafts book. Never sends. See docs/mail.md, 'Entwürfe'."""
from __future__ import annotations

import argparse
from pathlib import Path

from ...cli.command import Command
from ..drafts.draft_report import DraftReport
from ..drafts.draft_tools import DraftTools


class MailEntwurfSpeichernCommand(Command):
    def configure(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--konto", required=True, help="Konto (Ordnername im Profil oder ein eindeutiger Teil, "
                                                           "z. B. web.de); Absender ist seine Adresse")
        parser.add_argument("--an", action="append", required=True, metavar="ADRESSE",
                            help="Empfänger (mehrfach möglich)")
        parser.add_argument("--betreff", required=True, help="Betreff")
        parser.add_argument("--text", required=True, type=Path, help="Textdatei (UTF-8), wird der Mailtext")
        parser.add_argument("--anhang", action="append", default=[], type=Path, metavar="PFAD",
                            help="Anhang (mehrfach möglich)")
        parser.add_argument("--trotzdem", action="store_true",
                            help="auch speichern, wenn Gunnar den letzten Entwurf zum Betreff bearbeitet hat")
        parser.add_argument("--dry-run", action="store_true",
                            help="nur prüfen und zeigen, kein Fenster, nichts gespeichert")

    def run(self, args, ctx) -> int:
        tools = DraftTools(ctx)
        out = ctx.output
        report = DraftReport()
        account = tools.account(args.konto)
        saver = tools.saver()
        plan = saver.plan(account, args.an, args.betreff, args.text, args.anhang)
        previous = saver.guard(tools.checker(), plan, args.trotzdem)
        if previous is not None:
            out.info("Letzter Entwurf zu diesem Betreff:")
            out.lines(report.lines(previous), prefix="  ")
        if args.dry_run:
            out.info(f"Gunnar, Vorschau (nichts geöffnet, nichts gespeichert): Entwurf Nr. {plan.nr} im Konto "
                     f"{account.account}, Ordner {account.drafts_folder}.")
            out.lines([f"Von:     {account.address}", f"An:      {', '.join(plan.to)}", f"Betreff: {plan.subject}",
                       f"Text:    {len(plan.text)} Zeichen aus {args.text}"]
                      + [f"Anhang:  {p.name} ({p.stat().st_size:,} Bytes)".replace(",", ".") for p, _ in plan.attachments])
            return 0
        out.info(f"Gunnar, ich öffne jetzt kurz das Verfassen-Fenster („{plan.subject}“), speichere es als Entwurf "
                 "und schließe es wieder - nichts wird gesendet.")
        entry = saver.save(plan)
        for warning in saver.warnings:
            if warning.startswith("  "):
                out.line(warning)       # a changed sentence under the warning before it
            else:
                out.warn(warning)
        copies = f" ({entry.copies} Kopien im Ordner, die jüngste zählt)" if entry.copies > 1 else ""
        out.info(f"Entwurf Nr. {entry.nr} liegt im Ordner {entry.drafts_folder} des Kontos {entry.account} "
                 f"(Mail {entry.mail_id}){copies}. Später: 'papierkram mail entwurf stand {entry.nr}'.")
        return 0
