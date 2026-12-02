"""What the list commands (liste, suche, zeige) share about the classification (wichtigkeit, kategorie): the
options --wichtig-ab / --kategorie / --nach-wichtigkeit, their check against the catalogue, the compact
' W8' mark of a list line and the rows of 'zeige'. Nothing is stored here."""
from __future__ import annotations

import dataclasses

from ..archive.archived_document import ArchivedDocument
from ..archive.paper_filter import PaperFilter
from ..classification.classification_error import ClassificationError
from ..classification.classification_rules import ClassificationRules


class ClassificationDisplay:
    SOURCES = {"api": "Modell", "geschaetzt": "geschätzt"}

    @staticmethod
    def add_options(parser) -> None:
        parser.add_argument("--wichtig-ab", type=int, metavar="N",
                            help="nur Papiere mit Wichtigkeit ab N (1 bis 10)")
        parser.add_argument("--kategorie", metavar="HAUPT[/UNTER]",
                            help="nur Papiere dieser Kategorie (Schlüssel aus regeln/einstufung.toml)")
        parser.add_argument("--nach-wichtigkeit", action="store_true",
                            help="die wichtigsten zuerst (bei gleicher Wichtigkeit bleibt die Reihenfolge)")

    @classmethod
    def paper_filter(cls, args, session, base: PaperFilter) -> PaperFilter:
        """base plus --wichtig-ab / --kategorie; a value outside the range or the catalogue refuses"""
        low, high = ClassificationRules.IMPORTANCE
        if args.wichtig_ab is not None and not low <= args.wichtig_ab <= high:
            raise ClassificationError(f"Gunnar, --wichtig-ab {args.wichtig_ab}: {low} bis {high} erwartet")
        category = ""
        if args.kategorie:
            rules = session.classification
            category = args.kategorie.strip().casefold()
            main, _, sub = category.partition("/")
            if not rules.known(main, sub):
                raise ClassificationError(f"Gunnar, Kategorie {args.kategorie!r} steht nicht in {rules.FILE_NAME} - "
                                          f"möglich: {', '.join(rules.pairs())}")
        return dataclasses.replace(base, importance_from=args.wichtig_ab, category=category)

    @staticmethod
    def scope(args) -> list[str]:
        return ([f"Wichtigkeit ab {args.wichtig_ab}"] if args.wichtig_ab is not None else []) \
            + ([f"Kategorie {args.kategorie}"] if args.kategorie else [])

    @classmethod
    def line(cls, doc: ArchivedDocument) -> str:
        """the list line, ending with ' W8' for a document with an importance"""
        return doc.line() + (f" W{doc.importance}" if doc.importance is not None else "")

    @staticmethod
    def by_importance(items, document=lambda item: item):
        """stable sort, the most important first (no importance last)"""
        return sorted(items, key=lambda item: -(document(item).importance or 0))

    @classmethod
    def rows(cls, doc: ArchivedDocument, session) -> list[tuple[str, str]]:
        """('Wichtigkeit', '8 (Modell)'), ('Kategorie', 'Steuer / Lohnsteuer (steuer/lohnsteuer) (von Hand)')"""
        source = cls.SOURCES.get(doc.classification_source, "")
        mark = lambda field: " (von Hand)" if field in doc.classification_hand else (f" ({source})" if source else "")
        rows = []
        if doc.importance is not None:
            rows.append(("Wichtigkeit", f"{doc.importance}{mark('wichtigkeit')}"))
        if doc.category:
            rows.append(("Kategorie", f"{session.classification.title(doc.category, doc.subcategory)} "
                                      f"({doc.category}/{doc.subcategory}){mark('kategorie')}"))
        return rows
