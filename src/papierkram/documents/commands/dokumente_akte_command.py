"""papierkram dokumente akte <ref> <bereich/akte> [--entfernen]: assign a document to an Akte (or remove
it) in its sidecar. Warns when the Akte is not in the Akten index ('papierkram akten sync'). Always the
named file only - also a version (Fassung): a link is a pointer, each file keeps its own Akten; the
paper belongs to every Akte of any of its files."""
from __future__ import annotations

from ...cli.command import Command
from ...contracts.repository import ContractRepository
from ..archive.archive_session import ArchiveSession


class DokumenteAkteCommand(Command):
    def configure(self, parser):
        parser.add_argument("ref", help="id (mindestens 4 Zeichen) oder Dateiname")
        parser.add_argument("akte", help="<bereich>/<akte>, z. B. versicherung/beispiel_kfz")
        parser.add_argument("--entfernen", action="store_true", help="Zuordnung zu dieser Akte entfernen")

    def run(self, args, ctx) -> int:
        akte = ArchiveSession.akte_key(args.akte)
        session = ArchiveSession(ctx)
        doc = session.document(args.ref)
        stored = session.store.open(doc.path)
        akten = list(stored.header.akten)
        out = ctx.output
        name = f"{doc.sha256[:8]} {doc.file_name}"
        if args.entfernen:
            if akte not in akten:
                out.info(f"Gunnar, {name} gehört nicht zur Akte {akte} - nichts geändert.")
                out.lines(session.other_files_note(doc, "akte", [akte]), prefix="")
                return 0
            akten.remove(akte)
            text = f"Gunnar, {name} gehört nicht mehr zur Akte {akte}."
        else:
            if akte in akten:
                out.info(f"Gunnar, {name} gehört schon zur Akte {akte}.")
                return 0
            akten.append(akte)
            text = f"Gunnar, {name} gehört jetzt zur Akte {akte}."
        session.index_document(session.store.rewrite(stored, stored.header.replace(akten=akten)))
        out.info(text)
        if not args.entfernen and akte not in ContractRepository(ctx.database).keys():
            out.warn(f"die Akte {akte} steht nicht im Akten-Index - Tippfehler? Sonst 'papierkram akten new {akte}' "
                     "oder 'papierkram akten sync'.")
        return 0
