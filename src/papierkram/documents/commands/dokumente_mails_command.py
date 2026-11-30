"""papierkram dokumente mails [wörter…] [--fts X] [--from TEIL] [--subject TEIL] [--since D] [--until D]
[--account A] [--folder F] [--class K] [--level hoch|mittel] [--alle-mails] [--ids ID…] [--bilder]
[--bild-min-kb N] [--ohne-absender TEIL]… [--ohne-anhang MUSTER]… | [--nur-anhang MUSTER]… [--mit-beipack] [--akte K] [--tag T]… [--lokal] [--modell ID] [--limit N]
[--budget USD] [--parallel N] [--dry-run] [--ausfuehrlich] [--json]: the document attachments of
selected mails into the archive in one step (documents.mailsource.MailArchiveRun).

Default: the document attachments (PDF, .txt, Office/OpenDocument, csv, html, xml, ics, ...: every
type FileTypes reads, and zip archives, unpacked by the intake) of all finance-relevant, not deleted
mails that have one, no limit on count or years; --alle-mails lifts 'finance-relevant', --ids takes
exactly these mails (those without a wanted attachment are not read). --bilder adds JPEG/PNG from
--bild-min-kb on. Senders matching --ohne-absender or [mail] ohne_absender of regeln/archivquellen.toml
are left out, and so are mails from or to a shared mailbox ([mail] ohne_adresse: whole addresses, never
archived, never sent, not even with --lokal), attachments whose name matches --ohne-anhang (or matches no
--nur-anhang pattern: the complement; both together are an error; listed as 'zurueckgehalten'), and shop boilerplate attachments by name ([beipack]: AGB, Widerruf, Datenschutz;
reported as a group) unless --mit-beipack. Every attachment goes through the intake (duplicates, versions, bank statement guard,
budget, provenance [[herkunft]] with the mail); --dry-run previews with the sender domains."""
from __future__ import annotations

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..intake.intake_options import IntakeOptions
from ..intake.intake_output import IntakeOutput
from ..intake.intake_presets import IntakePresets
from ..intake.source_collector import SourceCollector
from ..mailsource.attachment_filter import AttachmentFilter
from ..mailsource.mail_archive_run import MailArchiveRun
from ..mailsource.mail_run_text import MailRunText
from ..mailsource.mail_selection import MailSelection
from ..mailsource.sender_domain_table import SenderDomainTable


class DokumenteMailsCommand(Command):
    def configure(self, parser):
        parser.add_argument("woerter", nargs="*", help="Wörter, die alle in der Mail vorkommen müssen (wie 'mail search')")
        parser.add_argument("--fts", help="eigener FTS5-Ausdruck, z. B. '\"Vertrag 12345\" OR versicherung'")
        parser.add_argument("--from", dest="sender", metavar="TEIL", help="Teil von Absenderadresse oder -name")
        parser.add_argument("--subject", metavar="TEIL", help="Teil des Betreffs")
        parser.add_argument("--since", metavar="JJJJ-MM-TT", help="Mails ab diesem Tag")
        parser.add_argument("--until", metavar="JJJJ-MM-TT", help="Mails bis zu diesem Tag")
        parser.add_argument("--account", help="Teil des Kontonamens, z. B. web.de")
        parser.add_argument("--folder", help="Teil des Ordners, z. B. INBOX")
        parser.add_argument("--class", dest="finance_class", help="Finanzklasse, z. B. versicherung")
        parser.add_argument("--level", dest="finance_level", choices=("hoch", "mittel"), help="Finanzstufe")
        parser.add_argument("--alle-mails", action="store_true",
                            help="nicht nur finanzrelevante Mails (Standard: nur finanzrelevante)")
        parser.add_argument("--ids", type=int, nargs="+", metavar="ID",
                            help="genau diese Mails (IDs aus 'papierkram mail search'), ohne weitere Suchfilter")
        parser.add_argument("--bilder", action="store_true",
                            help="auch JPEG/PNG-Anhänge (Standard: Dokumente wie PDF, Office, Tabellen, ZIP)")
        parser.add_argument("--bild-min-kb", type=int, default=AttachmentFilter.DEFAULT_IMAGE_MIN_KB, metavar="N",
                            help=f"Bilder erst ab N kB (Standard {AttachmentFilter.DEFAULT_IMAGE_MIN_KB}; "
                                 "kleinere sind meist Logos)")
        parser.add_argument("--ohne-absender", action="append", default=[], metavar="TEIL",
                            help="Absender auslassen, deren Adresse TEIL enthält, z. B. eine Firmendomain (mehrfach)")
        parser.add_argument("--ohne-anhang", action="append", default=[], metavar="MUSTER",
                            help="Anhänge auslassen, deren Name auf MUSTER passt, z. B. 'IMG_00*' oder '*lohn*' "
                                 "(Platzhalter * ?, Groß-/Kleinschreibung egal; mehrfach); sie stehen auf der "
                                 "Liste 'nicht aufgenommen'. ZIP-Anhänge werden dabei ganz ausgelassen "
                                 "(ihre Dateien lassen sich nicht prüfen)")
        parser.add_argument("--nur-anhang", action="append", default=[], metavar="MUSTER",
                            help="nur Anhänge nehmen, deren Name auf MUSTER passt (das Gegenstück zu --ohne-anhang: "
                                 "ein zweiter Lauf nimmt genau, was der erste ausgelassen hat; mehrfach; nicht "
                                 "zusammen mit --ohne-anhang; ein ZIP nur, wenn sein eigener Name passt)")
        IntakeOptions.add_boilerplate(parser, "Anhänge nach Namen")
        parser.add_argument("--akte", help="<bereich>/<akte>: jedes Dokument dieser Akte zuordnen")
        parser.add_argument("--tag", action="append", default=[], help="Schlagwort für jedes Dokument (mehrfach)")
        IntakeOptions.add(parser)

    def run(self, args, ctx) -> int:
        selection = MailSelection(
            words=tuple(args.woerter), fts=args.fts, sender=args.sender, subject=args.subject, since=args.since,
            until=args.until, account=args.account, folder=args.folder, finance_class=args.finance_class,
            finance_level=args.finance_level, all_mails=args.alle_mails, ids=tuple(args.ids or ()))
        presets = IntakePresets(akten=(ArchiveSession.akte_key(args.akte),) if args.akte else (),
                                tags=tuple(args.tag))
        collector = SourceCollector(ctx.data_dir, presets, local=args.lokal)
        intake = IntakeOptions.intake(ctx, args)
        attachment_filter = AttachmentFilter(images=args.bilder, image_min_kb=args.bild_min_kb,
                                             boilerplate=IntakeOptions.boilerplate(intake, args),
                                             without=tuple(args.ohne_anhang), only=tuple(args.nur_anhang))
        progress = None if args.json else ctx.output.line
        report, intake_report = MailArchiveRun(ctx, selection, attachment_filter, tuple(args.ohne_absender),
                                               collector, intake, progress).run()
        text = MailRunText(report, SenderDomainTable(report.domains, intake_report.results, intake.shown), args.dry_run,
                           args.ausfuehrlich)
        code = IntakeOutput.finish(ctx, intake_report, args.json,
                                   "Gunnar, in diesen Mails gibt es keinen passenden Anhang.", args.ausfuehrlich,
                                   head=text.head(), tail=text.tail(),
                                   extra=text.to_dict())
        if report.failures:
            ctx.output.error(f"{len(report.failures)} Mail(s) nicht lesbar - 'papierkram mail index' ausführen und "
                             "erneut starten (Abgelegtes wird dann erkannt).")
            return 1
        return code
