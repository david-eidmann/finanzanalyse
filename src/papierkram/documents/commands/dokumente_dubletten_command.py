"""papierkram dokumente dubletten [liste] [--json]: papers with versions (Fassungen), links that point
nowhere, certain pairs not yet linked and possible pairs ("mögliche Dublette").
papierkram dokumente dubletten suchen [--dry-run] [--json]: the whole archive - textabdruck back-filled
from the originals' text layers (written into the sidecars; that is the only write), then certain and
possible pairs listed, each with the exact command that links it. Nothing is linked automatically -
neither here nor after an intake (the matcher took different papers for one, so Gunnar decides).
papierkram dokumente dubletten verknuepfen <haupt> <fassung> [--trotzdem]: link by hand - the only way to link.
papierkram dokumente dubletten trennen <a> <b>: unlink, or record 'not the same paper' - never proposed again.
Nothing is ever deleted and nothing copied: a link is fassung_von in the version's sidecar (VersionLinker).
The writing actions (suchen without --dry-run: textabdruck only, verknuepfen, trennen) hold the archive
run lock (ArchiveRunLock); liste and the dry run take none."""
from __future__ import annotations

import contextlib
import json

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..documents_error import DocumentsError
from ..intake.archive_run_lock import ArchiveRunLock
from ..versions.version_linker import VersionLinker
from ..versions.version_report import VersionReport
from ..versions.version_report_text import VersionReportText


class DokumenteDublettenCommand(Command):
    ACTIONS = {"liste": 0, "suchen": 0, "verknuepfen": 2, "trennen": 2}
    WRITING = ("suchen", "verknuepfen", "trennen")

    def configure(self, parser):
        parser.add_argument("aktion", nargs="?", default="liste", choices=list(self.ACTIONS),
                            help="liste (Standard), suchen, verknuepfen <haupt> <fassung>, trennen <a> <b>")
        parser.add_argument("refs", nargs="*", help="ids (mindestens 4 Zeichen) oder Dateinamen")
        parser.add_argument("--dry-run", action="store_true", help="bei suchen: auch keinen Textabdruck in die Begleitdateien schreiben")
        parser.add_argument("--trotzdem", action="store_true",
                            help="bei verknuepfen: auch ein Paar, das als verschieden vermerkt ist")
        parser.add_argument("--json", action="store_true", help="Ausgabe als JSON")

    def run(self, args, ctx) -> int:
        wanted = self.ACTIONS[args.aktion]
        if len(args.refs) != wanted:
            raise DocumentsError(f"Gunnar, 'dubletten {args.aktion}' braucht {wanted or 'keine'} Dokument-Angabe(n)"
                                 + (" (haupt und fassung)" if args.aktion == "verknuepfen" else
                                    " (a und b)" if args.aktion == "trennen" else ""))
        if args.dry_run and args.aktion != "suchen":
            raise DocumentsError("Gunnar, --dry-run gibt es nur bei 'dubletten suchen'")
        if args.trotzdem and args.aktion != "verknuepfen":
            raise DocumentsError("Gunnar, --trotzdem gibt es nur bei 'dubletten verknuepfen'")
        writes = args.aktion in self.WRITING and not args.dry_run
        lock = (ArchiveRunLock(ctx.data_dir, command=f"papierkram dokumente dubletten {args.aktion}") if writes
                else contextlib.nullcontext())
        with lock:
            session = ArchiveSession(ctx, quiet=args.json)
            linker = VersionLinker(session)
            return getattr(self, f"_{args.aktion}")(args, ctx, linker)

    def _liste(self, args, ctx, linker: VersionLinker) -> int:
        report = linker.listing()
        out = ctx.output
        if args.json:
            out.line(json.dumps(report.to_dict(), ensure_ascii=False, indent=1))
            return 0
        text = VersionReportText(report)
        lines = text.listing_lines()
        if not lines:
            out.info("Gunnar, im Archiv gibt es keine Fassungen und keine möglichen Dubletten.")
        else:
            out.info("Gunnar, Fassungen und Dubletten im Archiv:")
            out.lines(lines, prefix="")
        out.line(text.statistics())
        return 0

    def _suchen(self, args, ctx, linker: VersionLinker) -> int:
        report = linker.search(dry_run=args.dry_run)
        out = ctx.output
        if args.json:
            out.line(json.dumps(report.to_dict(), ensure_ascii=False, indent=1))
            return 0
        text = VersionReportText(report)
        lines = text.run_lines()
        head = "Probelauf, nichts geschrieben" if args.dry_run else "Archiv nach Fassungen durchsucht"
        out.info(f"Gunnar, {head} - {VersionReport.NOTHING_LINKED}" + (". Nichts gefunden." if not lines else ":"))
        out.lines(lines, prefix="")
        out.line(text.statistics())
        return 0

    def _verknuepfen(self, args, ctx, linker: VersionLinker) -> int:
        links, notes = linker.link(args.refs[0], args.refs[1], force=args.trotzdem)
        out = ctx.output
        if args.json:
            out.line(json.dumps({"verknuepft": [l.to_dict() for l in links], "hinweise": notes},
                                ensure_ascii=False, indent=1))
            return 0
        out.lines(notes, prefix="Hinweis: ")
        if not links:
            out.info("Gunnar, nichts zu tun - schon verknüpft.")
            return 0
        out.info(f"Gunnar, verknüpft - beide Dateien bleiben unverändert, gezeigt wird das Papier einmal über "
                 f"{links[0].main.sha256[:8]} {links[0].main.file_name}:")
        for link in links:
            out.line(f"  {link.line()}")
        return 0

    def _trennen(self, args, ctx, linker: VersionLinker) -> int:
        result = linker.separate(args.refs[0], args.refs[1])
        out = ctx.output
        if args.json:
            out.line(json.dumps(result.to_dict(), ensure_ascii=False, indent=1))
        else:
            out.info(result.text())
        return 0
