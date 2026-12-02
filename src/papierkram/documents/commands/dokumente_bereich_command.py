"""papierkram dokumente bereich <ref> [<kürzel> [text]] [--offen | --kein]: set or correct the chunk label of
one archived document by hand - where the paper lies (the separator slip 'V1 Vogler Ordner'). --offen marks
it open again (its slip is not scanned yet), --kein removes the label. Without kürzel and option: shows the
label. The sidecar is rewritten through the store (a hand edit is never lost) - ChunkService, the same way
the scan stack completes open documents. Always the named file only (also a version: each file keeps its
own label)."""
from __future__ import annotations

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..archive.chunk_error import ChunkError
from ..archive.chunk_service import ChunkService


class DokumenteBereichCommand(Command):
    def configure(self, parser):
        parser.add_argument("ref", help="id (mindestens 4 Zeichen) oder Dateiname")
        parser.add_argument("kuerzel", nargs="?", metavar="kürzel", help="Kürzel des Trennzettels, z. B. V1")
        parser.add_argument("text", nargs="*", help="Text des Trennzettels, z. B. Vogler Ordner")
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--offen", action="store_true",
                           help="als offen markieren (Trennzettel noch nicht gescannt)")
        group.add_argument("--kein", action="store_true", help="Bereich entfernen")

    def run(self, args, ctx) -> int:
        if (args.offen or args.kein) and (args.kuerzel or args.text):
            raise ChunkError("Gunnar, --offen und --kein ohne Kürzel und Text angeben")
        session = ArchiveSession(ctx)
        doc = session.document(args.ref)
        name = f"{doc.sha256[:8]} {doc.file_name}"
        out = ctx.output
        stored = session.store.open(doc.path)
        service = ChunkService(session)
        if args.offen:
            after = service.mark_open(stored)
        elif args.kein:
            after = service.clear(stored)
        elif args.kuerzel:
            after = service.set_chunk(stored, args.kuerzel, " ".join(args.text))
        else:
            out.info(f"Gunnar, {name}: {self.label(stored.header)}.")
            return 0
        if after.header == stored.header:
            out.info(f"Gunnar, {name}: {self.label(after.header)} - nichts geändert.")
        else:
            out.info(f"Gunnar, {name}: jetzt {self.label(after.header)} (vorher {self.label(stored.header)}).")
        return 0

    @staticmethod
    def label(header) -> str:
        if header.bereich_offen:
            return "Bereich offen"
        if header.bereich or header.bereich_text:
            return "Bereich " + " ".join(t for t in (header.bereich, f"„{header.bereich_text}“"
                                                     if header.bereich_text else "") if t)
        return "kein Bereich"
