"""papierkram dokumente einstufung <ref> [--wichtigkeit N] [--kategorie HAUPT[/UNTER]] [--weg FELD ...]: show or set
the classification of one archived document by hand. A value set here counts as Gunnar's (no fingerprint in
[einstufung]) and no run ever overwrites it; --weg wichtigkeit|kategorie|alles empties the field and gives it
back to the program (the next 'dokumente einstufen' fills it again). Without options: shows the values, who set
them and the catalogue titles. Always the named file only."""
from __future__ import annotations

from ...cli.command import Command
from ..archive.archive_session import ArchiveSession
from ..archive.document_header import DocumentHeader
from ..classification.classification_error import ClassificationError
from ..classification.classification_rules import ClassificationRules
from ..classification.classification_stamp import ClassificationStamp


class DokumenteEinstufungCommand(Command):
    CLEARABLE = {"wichtigkeit": ("wichtigkeit",), "kategorie": ("kategorie", "unterkategorie"),
                 "alles": ("wichtigkeit", "kategorie", "unterkategorie")}

    def configure(self, parser):
        parser.add_argument("ref", help="id (mindestens 4 Zeichen) oder Dateiname")
        parser.add_argument("--wichtigkeit", type=int, metavar="N", help="Wichtigkeit 1 bis 10 von Hand setzen")
        parser.add_argument("--kategorie", metavar="HAUPT/UNTER",
                            help="Kategorie von Hand setzen (Schlüssel aus regeln/einstufung.toml; ohne /UNTER: "
                                 "Unterkategorie sonstiges)")
        parser.add_argument("--weg", action="append", choices=sorted(self.CLEARABLE), default=[],
                            help="Feld leeren und dem Programm zurückgeben (wichtigkeit, kategorie, alles)")

    def run(self, args, ctx) -> int:
        session = ArchiveSession(ctx)
        rules = session.classification
        doc = session.document(args.ref)
        name = f"{doc.sha256[:8]} {doc.file_name}"
        stored = session.store.open(doc.path)
        header = stored.header
        changes = {}
        if args.wichtigkeit is not None:
            low, high = ClassificationRules.IMPORTANCE
            if not low <= args.wichtigkeit <= high:
                raise ClassificationError(f"Gunnar, --wichtigkeit {args.wichtigkeit}: {low} bis {high} erwartet")
            changes["wichtigkeit"] = args.wichtigkeit
        if args.kategorie:
            main, _, sub = args.kategorie.strip().casefold().partition("/")
            sub = sub or ClassificationRules.OTHER
            if not rules.known(main, sub):
                raise ClassificationError(f"Gunnar, Kategorie {args.kategorie!r} steht nicht in {rules.FILE_NAME} - "
                                          f"möglich: {', '.join(rules.pairs())}")
            changes.update(kategorie=main, unterkategorie=sub)
        cleared = {f for choice in args.weg for f in self.CLEARABLE[choice]}
        if cleared & set(changes):
            raise ClassificationError("Gunnar, ein Feld kann nicht zugleich gesetzt und geleert werden")
        out = ctx.output
        if not changes and not cleared:
            out.info(f"Gunnar, {name}: {self.label(header, rules)}.")
            return 0
        after = header
        if cleared:
            after = ClassificationStamp.clear(after, cleared)
        if changes:
            after = ClassificationStamp.hand(after, **changes)
        if after == header:
            out.info(f"Gunnar, {name}: {self.label(header, rules)} - nichts geändert.")
            return 0
        session.index_document(session.store.rewrite(stored, after))
        out.info(f"Gunnar, {name}: jetzt {self.label(after, rules)} (vorher {self.label(header, rules)}).")
        return 0

    @staticmethod
    def label(h: DocumentHeader, rules: ClassificationRules) -> str:
        hand = h.classification_by_hand()
        source = {"api": "Modell", "geschaetzt": "geschätzt"}.get(h.einstufung.quelle, "") if h.einstufung else ""
        mark = lambda field: " (von Hand)" if field in hand else (f" ({source})" if source else "")
        parts = [f"Wichtigkeit {h.wichtigkeit}{mark('wichtigkeit')}" if h.wichtigkeit is not None
                 else "Wichtigkeit offen"]
        parts.append(f"Kategorie {rules.title(h.kategorie, h.unterkategorie)} ({h.kategorie}/{h.unterkategorie})"
                     f"{mark('kategorie')}" if h.kategorie else "Kategorie offen")
        return ", ".join(parts)
