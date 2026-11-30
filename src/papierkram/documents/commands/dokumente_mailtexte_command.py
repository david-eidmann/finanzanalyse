"""papierkram dokumente mailtexte [--since JJJJ-MM-TT] [--until JJJJ-MM-TT] [--ids ID…] [--ohne-id ID…]
[--ohne-betreff MUSTER]… [--ohne-absender TEIL]… [--ohne-konto TEIL]… [--ohne-inhalt MUSTER]…
[--nur-zurueckgehaltene] [--nur-einordnen] [--akte K]
[--tag T]… [--lokal] [--modell ID] [--limit N] [--budget USD] [--parallel N] [--dry-run] [--ausfuehrlich]
[--json] [--nochmal]: mail conversations (the TEXT of the mails, selected by regeln/mailtexte.toml) as
documents into the archive (documents.mailsource.MailTextRun).

Each conversation becomes ONE .mailtext file (every mail complete) that enters through the ordinary
intake: read locally, one header call to the API on the reading text. A conversation whose mails are
all in one archived document is never sent again; one that grew becomes a new document and the old one
its version. Held back - never sent: subject patterns and the other lists of [zurueckhalten], --ohne-*;
a hit on any mail holds the whole conversation back (list 'nicht aufgenommen', 'zurueckgehalten').
--nur-zurueckgehaltene --lokal stores exactly those locally. Gunnar's private name list (settings.toml
[privat] nur_lokal and familienname, plus --ohne-inhalt): a conversation whose text names one goes the
local path in the same run - certain locally, or after a classification call on excerpts
(NameClassification); --nur-einordnen makes only those calls and stores nothing. Shared mailboxes
([mail] ohne_adresse of regeln/archivquellen.toml) are out entirely. --limit N takes the N newest new conversations (a pilot)."""
from __future__ import annotations

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..intake.intake_options import IntakeOptions
from ..intake.intake_output import IntakeOutput
from ..intake.intake_presets import IntakePresets
from ..mailsource.mail_text_run import MailTextRun
from ..mailsource.mail_text_run_text import MailTextRunText
from ..mailtext.conversation_names import ConversationNames
from ..mailtext.hold_back import HoldBack
from ..mailtext.mail_text_rules import MailTextRules
from ..private_names import PrivateNames


class DokumenteMailtexteCommand(Command):
    def configure(self, parser):
        parser.add_argument("--since", metavar="JJJJ-MM-TT", help="Gespräche, deren letzte Mail ab diesem Tag kam")
        parser.add_argument("--until", metavar="JJJJ-MM-TT", help="Gespräche, deren letzte Mail bis zu diesem Tag kam")
        parser.add_argument("--ids", type=int, nargs="+", metavar="ID",
                            help="nur die Gespräche, zu denen eine dieser Mails gehört (IDs aus 'papierkram mail search')")
        parser.add_argument("--ohne-id", type=int, nargs="+", default=[], metavar="ID",
                            help="Gespräche mit einer dieser Mails zurückhalten (nie an die API)")
        parser.add_argument("--ohne-betreff", action="append", default=[], metavar="MUSTER",
                            help="Gespräche zurückhalten, in denen ein Betreff auf MUSTER passt, z. B. '*lohn*' "
                                 "(Platzhalter * ?, Groß-/Kleinschreibung egal; mehrfach)")
        parser.add_argument("--ohne-absender", action="append", default=[], metavar="TEIL",
                            help="Gespräche zurückhalten, in denen eine Adresse (Absender oder Empfänger) TEIL "
                                 "enthält (mehrfach)")
        parser.add_argument("--ohne-konto", action="append", default=[], metavar="TEIL",
                            help="Gespräche zurückhalten, deren Mails in einem Mailkonto mit TEIL liegen (mehrfach)")
        parser.add_argument("--ohne-inhalt", action="append", default=[], metavar="MUSTER",
                            help="Gespräche, in deren Mails (Text, Betreff, Namen, Adressen, Anhangnamen) MUSTER "
                                 "als ganzes Wort bzw. Wortfolge steht, nur lokal ablegen (nie an die API, im selben "
                                 "Lauf) - zusätzlich zu settings.toml [privat] nur_lokal. Groß-/Kleinschreibung "
                                 "egal, ä = ae, ß = ss; Leer- und Satzzeichen im Muster passen auf beliebige "
                                 "Leer-/Satzzeichen; * = beliebige Buchstaben/Ziffern im Wort, ? = genau eines; "
                                 "'Tom' trifft nicht 'Atomstrom'. Wie die Einstellungen: steht der Familienname "
                                 "daneben, sofort lokal, sonst Einordnung über die API (mehrfach)")
        parser.add_argument("--nur-einordnen", action="store_true",
                            help="nur die unklaren Namensfunde über die API einordnen (kleine Aufrufe mit "
                                 "Ausschnitten) und die Zahlen zeigen - nichts ablegen, nichts sonst senden")
        parser.add_argument("--nur-zurueckgehaltene", action="store_true",
                            help="genau die zurückgehaltenen Gespräche nehmen und nur lokal ablegen (nur mit --lokal)")
        parser.add_argument("--akte", help="<bereich>/<akte>: jedes Dokument dieser Akte zuordnen")
        parser.add_argument("--tag", action="append", default=[], help="Schlagwort für jedes Dokument (mehrfach)")
        IntakeOptions.add(parser)

    def run(self, args, ctx) -> int:
        presets = IntakePresets(akten=(ArchiveSession.akte_key(args.akte),) if args.akte else (),
                                tags=tuple(args.tag))
        rules = MailTextRules.load(ctx)
        intake = IntakeOptions.intake(ctx, args)
        hold_back = HoldBack(rules, ids=args.ohne_id, subjects=args.ohne_betreff, senders=args.ohne_absender,
                             accounts=args.ohne_konto, extra_senders=intake.rules.excluded_senders)
        run = MailTextRun(ctx, rules, hold_back, intake, presets, local=args.lokal,
                          held_only=args.nur_zurueckgehaltene, since=args.since, until=args.until,
                          ids=tuple(args.ids or ()), progress=None if args.json else ctx.output.line,
                          names=ConversationNames(PrivateNames.from_config(ctx.config, args.ohne_inhalt)),
                          classify_only=args.nur_einordnen)
        report, intake_report = run.run()
        text = MailTextRunText(report, args.dry_run, args.ausfuehrlich)
        code = IntakeOutput.finish(ctx, intake_report, args.json,
                                   "Gunnar, es gibt kein neues oder gewachsenes Gespräch.", args.ausfuehrlich,
                                   head=text.head(), tail=text.tail(), extra=text.to_dict())
        if report.unreadable:
            ctx.output.error(f"{len(report.unreadable)} Gespräch(e) nicht lesbar - 'papierkram mail index' ausführen und "
                             "erneut starten (Abgelegtes wird dann erkannt).")
            return 1
        return code
