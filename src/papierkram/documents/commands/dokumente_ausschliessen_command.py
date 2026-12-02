"""papierkram dokumente ausschliessen <eintrag>… [--ja --grund TEXT]: sources on the list 'nicht aufgenommen'
Gunnar never wants in the archive (phishing attachments, files that are no paperwork) - excluded for
good. <eintrag> is the handle of a row ('eintrag' in 'nicht-aufgenommen --json', the first 8 characters
in its text) or its content id ('id', when the bytes were read), a prefix of at least
ExclusionRecord.MIN_REF characters.

Without --ja only a preview (nothing changes): name, place, current reason. With --ja and a reason,
under the archive run lock: the exclusion record daten/dokumente/ausgeschlossen.toml gets an entry per
source (ExclusionRecord; keyed by the row's place key, plus its SHA-256 when known), then the rows
show 'ausgeschlossen' (ausgelassen, not a failure). Nothing of the source is opened, unpacked or sent.
From then on every intake path leaves the source out without opening it (Intake.excluded_sources).

--liste shows the record; --wiederzulassen EINTRAG is the way back (the entry stays as history and no
longer blocks; the row gets its old reason back until the next run looks at the source again)."""
from __future__ import annotations

import datetime as dt

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..documents_error import DocumentsError
from ..intake.archive_run_lock import ArchiveRunLock
from ..notfiled.exclusion_entry import ExclusionEntry
from ..notfiled.exclusion_record import ExclusionRecord
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_list import NotFiledList
from ..notfiled.not_filed_listing import NotFiledListing
from ..notfiled.not_filed_reason import NotFiledReason
from ..removal.document_removal import DocumentRemoval


class DokumenteAusschliessenCommand(Command):
    def configure(self, parser):
        parser.add_argument("refs", nargs="*", metavar="eintrag",
                            help="Eintrag der Liste 'nicht aufgenommen' (eintrag oder id, mindestens "
                                 f"{ExclusionRecord.MIN_REF} Zeichen)")
        parser.add_argument("--ja", action="store_true", help="wirklich ausschließen (sonst nur Vorschau)")
        parser.add_argument("--grund", default="", help="warum (Pflicht mit --ja, steht im Vermerk)")
        parser.add_argument("--liste", action="store_true", help="den Vermerk der ausgeschlossenen Quellen zeigen")
        parser.add_argument("--wiederzulassen", metavar="EINTRAG",
                            help="eine ausgeschlossene Quelle wieder zulassen: der nächste Lauf sieht sie wieder an")

    def run(self, args, ctx) -> int:
        if args.liste or args.wiederzulassen:
            if args.refs or args.ja or (args.liste and args.wiederzulassen):
                raise DocumentsError("Gunnar, --liste und --wiederzulassen stehen allein (ohne Einträge, --ja)")
            return self._readmit(args.wiederzulassen, ctx) if args.wiederzulassen else self._list(ctx)
        if not args.refs:
            raise DocumentsError("Gunnar, welche Einträge? Den Eintrag nennen ('papierkram dokumente "
                                 "nicht-aufgenommen' zeigt ihn als 'eintrag', mit --json vollständig)")
        if args.ja and not args.grund.strip():
            raise DocumentsError("Gunnar, ohne Grund wird nichts ausgeschlossen: --grund \"…\" angeben "
                                 "(steht im Vermerk)")
        if not args.ja:
            ArchiveSession(ctx)         # the index must be current: archived files are not on the list
            chosen = self._select(args.refs, ctx)
            self._show(ctx, chosen)
            if chosen:
                ctx.output.info(f"Vorschau: {len(chosen)} Eintrag/Einträge würden ausgeschlossen - nichts geändert. "
                                f"Ausschließen: 'papierkram dokumente ausschliessen {' '.join(args.refs)} --ja "
                                "--grund \"…\"'")
            return 0
        with ArchiveRunLock(ctx.data_dir):
            ArchiveSession(ctx)
            chosen = self._select(args.refs, ctx)
            if not chosen:
                return 0
            self._show(ctx, chosen)
            now = dt.datetime.now().replace(microsecond=0)
            entries = [self._entry(e, args.grund.strip(), now) for e in chosen]
            ExclusionRecord(ctx.data_dir).add(entries)
            NotFiledList(ctx.database).relabel((x.schluessel, NotFiledReason.EXCLUDED, x.text()) for x in entries)
        ctx.output.info(f"Gunnar, {len(entries)} Quelle(n) ausgeschlossen und im Vermerk {ExclusionRecord.FILE_NAME} "
                        f"festgehalten (Grund: {args.grund.strip()}). Kein Lauf öffnet oder nimmt sie mehr "
                        "('ausgeschlossen' auf der Liste 'nicht aufgenommen'); zurück mit 'papierkram dokumente "
                        "ausschliessen --wiederzulassen <eintrag>'.")
        return 0

    # --- selection -----------------------------------------------------------------------------------
    @staticmethod
    def _select(refs: list[str], ctx) -> list[NotFiledEntry]:
        """the visible rows the refs name (handle or content id prefix); unknown or ambiguous refs: one error
        naming them; rows excluded already are named and left out"""
        rows = NotFiledListing(ctx.database).entries()
        chosen: dict[str, NotFiledEntry] = {}
        unknown, ambiguous = [], []
        for raw in refs:
            ref = raw.strip().lower()
            if len(ref) < ExclusionRecord.MIN_REF:
                raise DocumentsError(f"Gunnar, {raw!r}: bitte den Eintrag mit mindestens {ExclusionRecord.MIN_REF} "
                                     "Zeichen nennen ('papierkram dokumente nicht-aufgenommen' zeigt ihn)")
            hits = [e for e in rows if e.handle.startswith(ref) or (e.sha256 and e.sha256.startswith(ref))]
            if not hits:
                unknown.append(raw)
            elif len(hits) > 1:
                ambiguous.append(f"{raw} ({', '.join(f'{e.handle[:8]} {e.name}' for e in hits)})")
            else:
                chosen.setdefault(hits[0].source_key, hits[0])
        if unknown or ambiguous:
            parts = []
            if unknown:
                parts.append(f"nicht auf der Liste 'nicht aufgenommen': {', '.join(unknown)}")
            if ambiguous:
                parts.append(f"mehrdeutig: {'; '.join(ambiguous)} - den Eintrag nennen")
            raise DocumentsError(f"Gunnar, {' / '.join(parts)} - nichts geändert")
        result = []
        for e in chosen.values():
            if e.reason == NotFiledReason.EXCLUDED:
                ctx.output.info(f"{e.handle[:8]} {e.name}: schon ausgeschlossen ({e.reason_text})")
            else:
                result.append(e)
        return result

    @staticmethod
    def _show(ctx, chosen: list[NotFiledEntry]) -> None:
        for e in chosen:
            size = f", {e.size_bytes} Bytes" if e.size_bytes is not None else ""
            ctx.output.info(f"{e.handle[:8]}  {e.name}{size}")
            ctx.output.lines([e.where(), f"bisher: {e.kind}, {e.reason.label}"
                              + (f": {e.reason_text}" if e.reason_text else "")], prefix="          ")

    @staticmethod
    def _entry(e: NotFiledEntry, reason: str, now: dt.datetime) -> ExclusionEntry:
        return ExclusionEntry(schluessel=e.source_key, id=e.sha256, name=e.name, groesse=e.size_bytes,
                              fundort=e.where(), grund=reason, vorher_grund=e.reason.code, vorher_text=e.reason_text,
                              ausgeschlossen_am=now, ausgeschlossen_von=DocumentRemoval.user())

    # --- the record ----------------------------------------------------------------------------------
    def _list(self, ctx) -> int:
        entries = ExclusionRecord(ctx.data_dir).entries()
        if not entries:
            ctx.output.info("Gunnar, es wurde noch keine Quelle ausgeschlossen.")
            return 0
        for e in entries:
            state = (f"wieder zugelassen am {e.wieder_zugelassen_am:%d.%m.%Y}" if not e.blocks else "bleibt draußen")
            ctx.output.info(f"{e.handle[:8]}  ausgeschlossen am {e.ausgeschlossen_am:%d.%m.%Y %H:%M} von "
                            f"{e.ausgeschlossen_von}: {e.name} - Grund: {e.grund} - {state}")
            if e.fundort:
                ctx.output.lines([e.fundort], prefix="          ")
        return 0

    def _readmit(self, ref: str, ctx) -> int:
        with ArchiveRunLock(ctx.data_dir):
            entry = ExclusionRecord(ctx.data_dir).readmit(ref, dt.datetime.now().replace(microsecond=0),
                                                          DocumentRemoval.user())
            NotFiledList(ctx.database).relabel([(entry.schluessel, NotFiledReason.of_code(entry.vorher_grund),
                                                 entry.vorher_text)], only=NotFiledReason.EXCLUDED)
        ctx.output.info(f"Gunnar, {entry.short()} ist wieder zugelassen: der nächste Lauf, der die Quelle sieht, "
                        "behandelt sie wieder normal (der Vermerk bleibt als Geschichte).")
        return 0
