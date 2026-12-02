"""papierkram dokumente entfernen <ref>… | --mail-adresse ADRESSE… [--ja --grund TEXT]: take documents out of
the archive again. Without --ja only a preview (nothing changes): id, date, title, provenance, versions,
Akten, open deadlines and Handlungsbedarf (prominent, they do not block), booking links. With --ja and a
reason: removal record first, versions repaired, booking links dropped, original and sidecar deleted
(DocumentRemoval) - under the archive run lock. A removed content does not come back with the next
intake run ('entfernt' on the list 'nicht aufgenommen').

--mail-adresse selects every document whose provenances are all mails to or from the address
(MailAddressMatcher); a document with another provenance as well stays and is named.
--liste shows the removal record; --wiederzulassen ID is the way back (the entry stays as history and
no longer blocks: the next intake run takes the file again)."""
from __future__ import annotations

import datetime as dt

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..archive.provenance import Provenance
from ..documents_error import DocumentsError
from ..intake.archive_run_lock import ArchiveRunLock
from ..removal.document_removal import DocumentRemoval
from ..removal.mail_address_matcher import MailAddressMatcher
from ..removal.removal_item import RemovalItem
from ..removal.removal_record import RemovalRecord


class DokumenteEntfernenCommand(Command):
    def configure(self, parser):
        parser.add_argument("refs", nargs="*", metavar="ref", help="id (mindestens 4 Zeichen) oder Dateiname")
        parser.add_argument("--mail-adresse", action="append", default=[], metavar="ADRESSE",
                            help="alle Dokumente, deren Herkunft nur Mails an oder von dieser Adresse sind (mehrfach)")
        parser.add_argument("--ja", action="store_true", help="wirklich entfernen (sonst nur Vorschau)")
        parser.add_argument("--grund", default="", help="warum (Pflicht mit --ja, steht im Vermerk)")
        parser.add_argument("--liste", action="store_true", help="den Vermerk der entfernten Dokumente zeigen")
        parser.add_argument("--wiederzulassen", metavar="ID",
                            help="ein entferntes Dokument wieder zulassen: der nächste Eingang nimmt die Datei wieder")

    def run(self, args, ctx) -> int:
        if args.liste or args.wiederzulassen:
            if args.refs or args.mail_adresse or args.ja or (args.liste and args.wiederzulassen):
                raise DocumentsError("Gunnar, --liste und --wiederzulassen stehen allein (ohne Dokumente, "
                                     "--mail-adresse, --ja)")
            return self._readmit(args.wiederzulassen, ctx) if args.wiederzulassen else self._list(ctx)
        if not args.refs and not args.mail_adresse:
            raise DocumentsError("Gunnar, welche Dokumente? Ids oder Dateinamen nennen oder --mail-adresse ADRESSE")
        if args.ja and not args.grund.strip():
            raise DocumentsError("Gunnar, ohne Grund wird nichts entfernt: --grund \"…\" angeben (steht im Vermerk)")
        matcher = MailAddressMatcher(ctx, args.mail_adresse) if args.mail_adresse else None
        if not args.ja:
            return self._preview(args, ctx, ArchiveSession(ctx), matcher)
        with ArchiveRunLock(ctx.data_dir):
            session = ArchiveSession(ctx)
            items = self._select(args, ctx, session, matcher)
            if not items:
                return 0
            self._show(ctx, items)
            removal = DocumentRemoval(session, dt.date.today())
            entries = removal.remove(items, args.grund, removal.user(), dt.datetime.now())
        ctx.output.info(f"Gunnar, {len(entries)} Dokument(e) entfernt und im Vermerk "
                        f"{RemovalRecord.FILE_NAME} festgehalten (Grund: {args.grund.strip()}).")
        repaired = [i for i in items if i.new_main is not None]
        for i in repaired:
            ctx.output.info(f"  Fassungen von {i.sha256[:8]}: Hauptdokument ist jetzt {i.new_main.sha256[:8]} "
                            f"{i.new_main.file_name}")
        ctx.output.info("Der nächste Eingang lässt diese Dateien aus ('entfernt' auf der Liste 'nicht aufgenommen'); "
                        "zurück mit 'papierkram dokumente entfernen --wiederzulassen <id>'. Der nächste "
                        "'papierkram backup run' löscht sie auch aus der Cloud-Sicherung.")
        return 0

    # --- selection and preview -----------------------------------------------------------------------
    def _select(self, args, ctx, session: ArchiveSession, matcher: MailAddressMatcher | None) -> list[RemovalItem]:
        out = ctx.output
        chosen = {}
        for ref in args.refs:
            doc = session.document(ref)
            chosen.setdefault(doc.sha256, doc)
        if matcher is not None:
            selection = matcher.select(session.repo.all())
            if selection.note:
                out.warn(selection.note)
            for doc in selection.chosen:
                chosen.setdefault(doc.sha256, doc)
            for doc, others in selection.kept:
                out.info(f"bleibt: {doc.sha256[:8]} {doc.title or doc.file_name}, weil auch aus "
                         + "; ".join(p.line() for p in others))
        if not chosen:
            out.info("Gunnar, nichts zu entfernen" + (f" für {', '.join(args.mail_adresse)}" if args.mail_adresse else "")
                     + ".")
            return []
        docs = sorted(chosen.values(), key=lambda d: (d.date, d.path))
        return DocumentRemoval(session, dt.date.today()).plan(docs)

    def _preview(self, args, ctx, session, matcher) -> int:
        items = self._select(args, ctx, session, matcher)
        if not items:
            return 0
        self._show(ctx, items)
        selection = " ".join([*(r for r in args.refs), *(f"--mail-adresse {a}" for a in args.mail_adresse)])
        ctx.output.info(f"Vorschau: {len(items)} Dokument(e) würden entfernt - nichts geändert. Entfernen: "
                        f"'papierkram dokumente entfernen {selection} --ja --grund \"…\"'")
        return 0

    def _show(self, ctx, items: list[RemovalItem]) -> None:
        out = ctx.output
        for item in items:
            d = item.document
            out.info(f"{d.sha256[:8]}  {d.date:%d.%m.%Y}  {d.sender + ': ' if d.sender else ''}{d.title or d.original_name}")
            lines = [d.path]
            lines += [f"Herkunft: {p.line()}" for p in d.origins] or ["Herkunft: keine vermerkt"]
            if d.akten:
                lines.append(f"Akten: {', '.join(d.akten)} (Zuordnung endet)")
            if d.version_of:
                lines.append(f"Fassung von {d.version_of[:8]} - das Hauptdokument bleibt unverändert")
            if item.new_main is not None:
                lines.append(f"Hauptdokument von {len(item.followers)} Fassung(en) - neues Hauptdokument: "
                             f"{item.new_main.sha256[:8]} {item.new_main.file_name}")
            out.lines(lines, prefix="          ")
            for e in item.deadlines:
                when = f" {e.date:%d.%m.%Y}" if e.date else ""
                out.warn(f"{d.sha256[:8]} hat offen: {e.KIND_LABELS[e.kind]}{when} {e.text} ({e.state})")
            if item.links:
                out.warn(f"{d.sha256[:8]} ist mit {len(item.links)} Buchung(en) verknüpft - die Verknüpfung wird "
                         "gelöst und im Vermerk festgehalten")

    # --- the record ----------------------------------------------------------------------------------
    def _list(self, ctx) -> int:
        entries = RemovalRecord(ctx.data_dir).entries()
        if not entries:
            ctx.output.info("Gunnar, es wurde noch kein Dokument entfernt.")
            return 0
        for e in entries:
            state = (f"wieder zugelassen am {e.wieder_zugelassen_am:%d.%m.%Y}" if not e.blocks
                     else "bleibt draußen")
            ctx.output.info(f"{e.id[:8]}  entfernt am {e.entfernt_am:%d.%m.%Y %H:%M} von {e.entfernt_von}: "
                            f"{e.titel or e.original}" + (f" ({e.absender})" if e.absender else "")
                            + f" - Grund: {e.grund} - {state}")
            ctx.output.lines([f"Herkunft: {p.line()}" for p in e.herkunft], prefix="          ")
        return 0

    def _readmit(self, ref: str, ctx) -> int:
        with ArchiveRunLock(ctx.data_dir):
            entry = RemovalRecord(ctx.data_dir).readmit(ref, dt.datetime.now().replace(microsecond=0),
                                                         DocumentRemoval.user())
        ctx.output.info(f"Gunnar, {entry.short()} ist wieder zugelassen: der nächste Eingang nimmt die Datei, wenn "
                        "sie dort liegt (der Vermerk bleibt als Geschichte).")
        if any(p.art == Provenance.SCAN for p in entry.herkunft):
            ctx.output.info("Es stammt aus einem Scan-Stapel: der nächste 'papierkram scan lauf' legt es wieder ab "
                            "(aus dem Scan-Speicher, ohne API-Aufruf).")
        return 0
