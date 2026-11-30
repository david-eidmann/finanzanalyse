"""papierkram akten add <Datei> --akte <bereich/akte> [--art A] [--datum JJJJ-MM-TT] [--titel ...]
[--from-inbox] [--verschieben] [--lokal] [--modell ID]

Files a document through the intake (like 'papierkram dokumente intake <Datei> --akte K'): the Akte
(must exist; '_unsortiert' = none), the <art> as tag (except 'sonstiges'), --datum and --titel are
presets that count as hand-set. With --from-inbox the file is a mail extract
(<data_dir>/inbox/mail/<ID>/<Datei>, or just <ID> when it holds one attachment): its JSON gives
hints, and the file leaves the inbox (JSON removed). --verschieben deletes the source after the
stored copy was verified; otherwise it stays."""
from __future__ import annotations

import datetime as dt

from ...cli.command import Command
from ...contracts.akte_layout import AkteLayout
from ..akten_root import AktenRoot
from ..archive.archive_session import ArchiveSession
from ..document_kind import DocumentKind
from ..documents_error import DocumentsError
from ..intake.intake import Intake
from ..intake.intake_output import IntakeOutput
from ..intake.intake_presets import IntakePresets
from ..intake.source_collector import SourceCollector
from ..intake.takeover_scanner import TakeoverScanner
from ..mail_inbox_item import MailInboxItem
from ..transcription.transcription_hints import TranscriptionHints


class AktenAddCommand(Command):
    def configure(self, parser):
        parser.add_argument("file", help="Datei; mit --from-inbox auch <ID>/<Datei> oder <ID> unter inbox/mail")
        parser.add_argument("--akte", required=True, help="<bereich>/<akte> oder _unsortiert (keine Akte)")
        parser.add_argument("--art", choices=list(DocumentKind.KINDS), help="Art des Dokuments (wird Schlagwort)")
        parser.add_argument("--datum", help="Datum des Dokuments JJJJ-MM-TT (sonst aus dem Dokument)")
        parser.add_argument("--titel", help="Titel (sonst aus dem Dokument)")
        parser.add_argument("--from-inbox", action="store_true",
                            help="Anhang aus dem Mail-Eingang (inbox/mail) mit JSON-Begleitdatei")
        parser.add_argument("--verschieben", action="store_true", help="Original nach der geprüften Ablage löschen")
        parser.add_argument("--lokal", action="store_true", help="nichts an die API senden (nur Textebene, nur_lokal)")
        parser.add_argument("--modell", help="Modell für die Transkription (Standard aus settings.toml [dokumente])")

    def run(self, args, ctx) -> int:
        akten = self._akte(args.akte, ctx)
        date = self._date(args.datum)
        tags = (args.art,) if args.art and args.art != TakeoverScanner.NO_TAG_KIND else ()
        presets = IntakePresets(akten=akten, tags=tags, datum=date, titel=args.titel)
        hints = TranscriptionHints(date=date, title=args.titel)
        collector = SourceCollector(ctx.data_dir, presets, local=args.lokal, quick_inbox=ctx.quick_inbox)
        intake = Intake(ctx, model=args.modell)
        with intake.run_lock():         # busy: stops before anything is collected (and lost)
            if args.from_inbox:
                item = MailInboxItem.load(MailInboxItem.locate(ctx.data_dir.inbox / SourceCollector.MAIL_DIR,
                                                               args.file))
                source = collector.mail(item, hints)
            else:
                source = collector.file(args.file, move=args.verschieben, hints=hints)
            report = intake.run([source], collector.notes, left_out=collector.not_filed)
        return IntakeOutput.finish(ctx, report, False, "Gunnar, nichts abgelegt.")

    @staticmethod
    def _akte(text: str, ctx) -> tuple[str, ...]:
        if text.strip().strip("/") == AkteLayout.UNSORTED:
            return ()
        key = ArchiveSession.akte_key(text)
        if not AktenRoot.from_context(ctx).akte_dir(key).is_dir():
            raise DocumentsError(f"Akte {key} gibt es nicht - zuerst 'papierkram akten new {key}'")
        return (key,)

    @staticmethod
    def _date(text: str | None) -> dt.date | None:
        if not text:
            return None
        try:
            return dt.date.fromisoformat(text)
        except ValueError:
            raise DocumentsError(f"--datum {text!r}: Datum JJJJ-MM-TT erwartet") from None
