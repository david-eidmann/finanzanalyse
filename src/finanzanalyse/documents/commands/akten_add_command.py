"""finanz akten add <Datei> --akte <bereich/akte> --art <art> [--datum JJJJ-MM-TT] [--titel ...]
[--from-inbox] [--verschieben]

Copies (or moves) a file into dokumente/ of the Akte under JJJJ-MM-TT_<art>_<kurztitel>.<ext>.
With --from-inbox the file is a mail extract (<data_dir>/inbox/mail/<ID>/<Datei>, or just <ID> when
it holds one attachment): date and title come from its JSON sidecar unless given, and the file
leaves the inbox (moved, sidecar deleted)."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from ...cli.command import Command
from ..akten_index import AktenIndex
from ..document_filer import DocumentFiler
from ..document_kind import DocumentKind
from ..document_name import DocumentName
from ..documents_error import DocumentsError
from ..mail_inbox_item import MailInboxItem


class AktenAddCommand(Command):
    def configure(self, parser):
        parser.add_argument("file", help="Datei; mit --from-inbox auch <ID>/<Datei> oder <ID> unter inbox/mail")
        parser.add_argument("--akte", required=True, help="<bereich>/<akte> oder _unsortiert")
        parser.add_argument("--art", required=True, choices=list(DocumentKind.KINDS))
        parser.add_argument("--datum", help="Datum des Dokuments JJJJ-MM-TT")
        parser.add_argument("--titel", help="Kurztitel (wird zu a-z0-9 und '-')")
        parser.add_argument("--from-inbox", action="store_true",
                            help="Anhang aus dem Mail-Eingang (inbox/mail) mit JSON-Begleitdatei")
        parser.add_argument("--verschieben", action="store_true", help="Original danach löschen")

    def run(self, args, ctx) -> int:
        index = AktenIndex(ctx)
        item = None
        if args.from_inbox:
            item = MailInboxItem.load(MailInboxItem.locate(ctx.data_dir.inbox / "mail", args.file))
            source = item.file
        else:
            source = Path(args.file)
        date = self._date(args.datum) or (item.date if item else None)
        title = args.titel or (item.title_suggestion() if item else None)
        if date is None:
            raise DocumentsError(f"{source.name}: --datum fehlt (Datum des Dokuments)")
        if not title:
            raise DocumentsError(f"{source.name}: --titel fehlt")
        try:
            name = DocumentName.build(date, args.art, title, source.suffix or ".bin")
        except ValueError as e:
            raise DocumentsError(f"{source.name}: {e}") from None
        move = args.verschieben or item is not None
        target = DocumentFiler(index.root).file(source, args.akte, name, move=move)
        if item is not None:
            item.remove()
        ctx.output.info(f"Gunnar, {source.name} liegt jetzt als {index.root.index_path(target)}"
                        f"{' (Original entfernt)' if move else ''}.")
        index.refresh()
        return 0

    @staticmethod
    def _date(text: str | None) -> dt.date | None:
        if not text:
            return None
        try:
            return dt.date.fromisoformat(text)
        except ValueError:
            raise DocumentsError(f"--datum {text!r}: Datum JJJJ-MM-TT erwartet") from None
