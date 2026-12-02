"""The JSON of /api/statistik: the archive in numbers for the charts of the overview, aggregated on the server
(ArchiveStatistics, no document is loaded). Every number that stands for papers carries 'filter' - the
parameters of /api/dokumente that list exactly those papers (None where no filter exists) - so the page never
builds a filter of its own.

- kategorien: per main category (most papers first, 'ohne Einstufung' and unknown keys last) papers, the sum of
  their wichtigkeit and the sub-categories; counted per paper by its main document (each paper once, the shares
  add up to 100 %). Filter 'kategorie' (known keys only; the filter takes any file of the paper - a paper whose
  version has another pair, 'kategorie_abweichend', is found under both), 'ohne Einstufung' 'merkmal=einstufung:ohne';
- merkmale: every PaperTraits measure with its base and segments (filter 'merkmal'); a 'sonstige' segment only
  when it has papers; the scan measure also names the papers whose separator slip is missing (filter bereich=offen,
  the count of /api/filter 'bereich_offen');
- nicht_aufgenommen: the reasons of the list with their counts (links go to the view 'Nicht aufgenommen');
- seiten: the page accounting of the scanner stacks (ScanBalance) or None."""
from __future__ import annotations

from ..documents.archive.archive_statistics import ArchiveStatistics
from ..documents.archive.category_count import CategoryCount
from ..documents.archive.paper_traits import PaperTraits
from ..documents.archive.trait_measure import TraitMeasure
from ..documents.classification.classification_rules import ClassificationRules


class StatisticsJson:
    NONE_TITLE = "ohne Einstufung"
    NONE_FILTER = {"merkmal": "einstufung:ohne"}
    OPEN_CHUNK = "bereich_offen"

    def __init__(self, rules: ClassificationRules | None):
        self.rules = rules

    def of(self, stats: ArchiveStatistics, not_filed: dict, pages: dict | None) -> dict:
        traits = stats.traits()
        total = traits[0].base if traits else 0
        return {"papiere": total, "kategorien": self.categories(stats.by_category()),
                "kategorie_abweichend": stats.papers_with_other_category(),
                "merkmale": [self.measure(t, stats) for t in traits],
                "nicht_aufgenommen": {**not_filed, "befehl": "papierkram dokumente nicht-aufgenommen"},
                "seiten": pages}

    # --- categories ----------------------------------------------------------------------------------
    def categories(self, counts: list[CategoryCount]) -> list[dict]:
        groups: dict[str, list[CategoryCount]] = {}
        for c in counts:
            groups.setdefault(c.category, []).append(c)
        result = [self.main(key, items) for key, items in groups.items()]
        return sorted(result, key=lambda m: (m["schluessel"] is None or not m["bekannt"], -m["anzahl"],
                                             m["titel"]))

    def main(self, key: str, items: list[CategoryCount]) -> dict:
        entry = self.entry(key)
        known = self.rules is None or entry is not None
        subs = sorted((self.sub(key, entry, c) for c in items), key=lambda s: (-s["anzahl"], s["titel"]))
        if not key:
            title, filter_ = self.NONE_TITLE, self.NONE_FILTER
        else:
            title = entry.title if entry is not None else (key if self.rules is None else f"{key} (unbekannt)")
            filter_ = {"kategorie": key} if known else None
        return {"schluessel": key or None, "titel": title, "bekannt": known,
                "anzahl": sum(c.count for c in items), "wichtigkeit": sum(c.weight for c in items),
                "filter": filter_, "unter": [] if not key else subs}

    def sub(self, main: str, entry, c: CategoryCount) -> dict:
        child = entry.sub(c.subcategory) if entry is not None and c.subcategory else None
        known = self.rules is None or (entry is not None and child is not None)
        if not c.subcategory:
            title = "ohne Unterkategorie"
        else:
            title = child.title if child is not None else (c.subcategory if self.rules is None
                                                            else f"{c.subcategory} (unbekannt)")
        return {"schluessel": f"{main}/{c.subcategory}" if c.subcategory else None, "titel": title,
                "bekannt": known and bool(c.subcategory), "anzahl": c.count, "wichtigkeit": c.weight,
                "filter": {"kategorie": f"{main}/{c.subcategory}"} if known and c.subcategory and main else None}

    def entry(self, key: str):
        if self.rules is None or not key:
            return None
        return next((c for c in self.rules.categories if c.key == key), None)

    # --- quality measures ----------------------------------------------------------------------------
    def measure(self, count, stats: ArchiveStatistics) -> dict:
        m: TraitMeasure = count.measure
        segments = [{"teil": s.key, "titel": s.title, "anzahl": n, "schwach": s.weak,
                     "filter": {"merkmal": f"{m.key}:{s.key}"}}
                    for s, n in count.segments if s.key != PaperTraits.OTHER or n]
        if m.key == "scan":
            segments.append({"teil": self.OPEN_CHUNK, "titel": "Bereich offen (Trennzettel fehlt)",
                             "anzahl": stats.open_chunks(), "schwach": True, "filter": {"bereich": "offen"}})
        return {"merkmal": m.key, "titel": m.title, "art": m.kind, "basis": count.base, "basis_titel": m.base_title,
                "hinweis": m.note or None, "teile": segments}
