"""papierkram dokumente tag add|remove <ref> <tag>...: set or remove tags on one document (written into
its sidecar in the display form). 'tag add <ref> erledigt' ticks a deadline off, 'bezahlt' a
payment. Always the named file only - also a version (Fassung): a link is a pointer, each file keeps
its own tags, and 'erledigt' on one file never closes another file's deadline (docs/archiv.md). A tag
that only another file of the paper carries is named when it is not found."""
from __future__ import annotations

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..archive.tag_service import TagService


class DokumenteTagCommand(Command):
    def configure(self, parser):
        parser.add_argument("aktion", choices=["add", "remove"], help="add = setzen, remove = entfernen")
        parser.add_argument("ref", help="id (mindestens 4 Zeichen) oder Dateiname")
        parser.add_argument("tags", nargs="+", help="Schlagwörter")

    def run(self, args, ctx) -> int:
        session = ArchiveSession(ctx)
        doc = session.document(args.ref)
        service = TagService(session.store, session.catalog, session.repo.tag_spellings())
        out = ctx.output
        if args.aktion == "add":
            change = service.add(doc.path, args.tags)
            done, none_text = "gesetzt", "hatte schon"
        else:
            change = service.remove(doc.path, args.tags)
            done, none_text = "entfernt", "hatte nicht"
        session.refresh()
        if change.changed:
            new = [t for t in change.changed if not session.catalog.known(t)]
            out.info(f"Gunnar, {doc.sha256[:8]} {doc.file_name}: {', '.join(change.changed)} {done}"
                     + (f" (neu: {', '.join(new)})" if new and args.aktion == "add" else "") + ".")
        if change.unchanged:
            out.info(f"Gunnar, {doc.sha256[:8]} {none_text}: {', '.join(change.unchanged)}.")
            if args.aktion == "remove":
                out.lines(session.other_files_note(doc, "tag", change.unchanged), prefix="")
        return 0
