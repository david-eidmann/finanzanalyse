"""Numbers about the archive for an overview and the choices of the list filters - aggregate SQL per
paper (ArchiveRepository: a paper is a main document with its valid versions; tags, Akten and origins
count for the paper when any of its files has them; year and sender are the main's). No document is
loaded besides newest(). Every list is complete, most papers first; cutting it is the caller's.

- totals(): ArchiveTotals (papers, files, versions, pages, API/local files, API tokens);
- by_year(): year of the paper date, newest year first;
- by_tag(): label = catalogue name, else the spelling used most; description from the catalogue;
- by_sender(): grouped by SenderKey (the key a PaperFilter takes), label = the spelling used by most
  papers; papers whose sender has no key (none given) are left out;
- by_akte() and without_akte();
- by_origin(): 'mail', 'datei', 'eingang', 'scan' and 'ohne' (no file of the paper has a recorded
  origin), kinds without papers left out;
- by_chunk(): the chunk labels (bereich) present - one entry per abbreviation (spellings that differ
  only in case are one; key and label: the spelling and text of the most papers, 'V1 Vogler Ordner');
  open_chunks(): the papers with an open file (bereich_offen);
- newest(limit): the papers received last (eingang, newest first);
- by_category(): papers per kategorie/unterkategorie of the main document (a partition: each paper once, ""
  = none) with the sum of their wichtigkeit; papers_with_other_category(): papers whose version has another pair;
- traits(): per quality measure of PaperTraits the papers of its base and of each segment (the SQL of the
  'merkmal' filter)."""
from __future__ import annotations

from ..versions.sender_key import SenderKey
from .archive_repository import ArchiveRepository
from .archive_totals import ArchiveTotals
from .archived_document import ArchivedDocument
from .category_count import CategoryCount
from .facet_count import FacetCount
from .paper_filter import PaperFilter
from .paper_traits import PaperTraits
from .provenance import Provenance
from .tag_catalog import TagCatalog
from .trait_count import TraitCount


class ArchiveStatistics:
    ORIGIN_TITLES = {Provenance.MAIL: "Mail", Provenance.FILE: "Datei/Ordner", Provenance.INBOX: "Eingang",
                     Provenance.SCAN: "Scan-Stapel", PaperFilter.NO_ORIGIN: "ohne Angabe"}

    def __init__(self, repo: ArchiveRepository, catalog: TagCatalog):
        self.repo = repo
        self.catalog = catalog

    def totals(self) -> ArchiveTotals:
        return ArchiveTotals(**self.repo.paper_totals())

    def by_year(self) -> list[FacetCount]:
        return [FacetCount(str(year), str(year), n) for year, n in self.repo.papers_by_year()]

    def by_tag(self) -> list[FacetCount]:
        spellings = self.repo.tag_spellings()
        result = []
        for key, n in self.repo.papers_by_value("SELECT sha256, tag_key AS value FROM document_tag"):
            entry = self.catalog.get(key)
            result.append(FacetCount(self.catalog.display(key, spellings), key, n, entry.beschreibung if entry else ""))
        return result

    def by_sender(self) -> list[FacetCount]:
        groups: dict[str, list[tuple[str, int]]] = {}
        for sender, n in self.repo.papers_by_sender():
            key = SenderKey.of(sender)
            if key:
                groups.setdefault(key, []).append((sender, n))
        result = [FacetCount(min(spellings, key=lambda s: (-s[1], s[0]))[0], key, sum(n for _, n in spellings))
                  for key, spellings in groups.items()]
        return sorted(result, key=lambda f: (-f.count, f.label, f.key))

    def by_akte(self) -> list[FacetCount]:
        return [FacetCount(akte, akte, n)
                for akte, n in self.repo.papers_by_value("SELECT sha256, akte_key AS value FROM document_akte")]

    def without_akte(self) -> int:
        return self.repo.papers_without("SELECT sha256 FROM document_akte")

    def by_origin(self) -> list[FacetCount]:
        counts = dict(self.repo.papers_by_value("SELECT sha256, kind AS value FROM document_origin"))
        counts[PaperFilter.NO_ORIGIN] = self.repo.papers_without("SELECT sha256 FROM document_origin")
        return [FacetCount(self.ORIGIN_TITLES[kind], kind, counts[kind])
                for kind in PaperFilter.ORIGINS if counts.get(kind)]

    def by_chunk(self) -> list[FacetCount]:
        groups: dict[str, list[tuple[str, str, int]]] = {}
        for chunk, text, n in self.repo.papers_by_chunk():
            groups.setdefault(chunk.strip().casefold(), []).append((chunk.strip(), text.strip(), n))
        result = []
        for entries in groups.values():
            chunk, text, _ = min(entries, key=lambda e: (-e[2], e[0], e[1]))
            label = f"{chunk} {text}" if text else chunk
            result.append(FacetCount(label, chunk, sum(e[2] for e in entries)))
        return sorted(result, key=lambda f: (-f.count, f.label, f.key))

    def open_chunks(self) -> int:
        counts = dict(self.repo.papers_by_value("SELECT sha256, 'offen' AS value FROM document WHERE chunk_open = 1"))
        return counts.get("offen", 0)

    def newest(self, limit: int = 10) -> list[ArchivedDocument]:
        return self.repo.by_shas(self.repo.paper_ids(order="received_desc", limit=limit))

    def by_category(self) -> list[CategoryCount]:
        return [CategoryCount(*row) for row in self.repo.papers_by_category()]

    def papers_with_other_category(self) -> int:
        return self.repo.papers_with_other_category()

    def traits(self) -> list[TraitCount]:
        traits = PaperTraits()
        keys = [(m, s) for m in traits.measures for s in m.segments]
        bases = [m for m in traits.measures if m.among]
        conditions = [traits.condition(f"{m.key}:{s.key}") for m, s in keys] + [(m.among, []) for m in bases]
        total, counts = self.repo.papers_matching(conditions)
        base_of = {m.key: n for m, n in zip(bases, counts[len(keys):])}
        return [TraitCount(m, base_of.get(m.key, total),
                           tuple((s, n) for (owner, s), n in zip(keys, counts) if owner is m))
                for m in traits.measures]
