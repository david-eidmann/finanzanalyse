"""GET /api/filter - the complete choices of the search filters with their paper counts (ArchiveStatistics).
'key' of a tag or sender is what /api/dokumente takes as 'tag' / 'absender'; 'bereiche' the chunk labels
present ('bereich' is what /api/dokumente takes), 'bereich_offen' the papers whose slip is not scanned yet; 'kategorien' the classification catalogue
({kategorie: 'haupt' or 'haupt/unter' = what /api/dokumente takes as 'kategorie', titel}); 'merkmale' every quality
measure segment of PaperTraits with its paper count ({merkmal: 'abschrift:kopf' = what /api/dokumente takes as
'merkmal', gruppe, titel, anzahl})."""
from __future__ import annotations

from ...documents.archive.archive_statistics import ArchiveStatistics
from ..json_response import JsonResponse
from ..response import Response
from ..route import Route
from ..ui_request import UiRequest
from ..ui_services import UiServices


class FilterRoute(Route):
    pattern = "/api/filter"

    def __init__(self, services: UiServices):
        super().__init__()
        self.services = services

    def handle(self, request: UiRequest) -> Response:
        with self.services.reader() as reader:
            stats = ArchiveStatistics(reader.repo, self.services.catalog())
            data = {
                "tags": [{"tag": f.label, "key": f.key, "anzahl": f.count, "beschreibung": f.description}
                         for f in stats.by_tag()],
                "akten": [{"akte": f.key, "anzahl": f.count} for f in stats.by_akte()],
                "absender": [{"absender": f.label, "key": f.key, "anzahl": f.count} for f in stats.by_sender()],
                "jahre": [{"jahr": int(f.key), "anzahl": f.count} for f in stats.by_year()],
                "herkunft": [{"art": f.key, "titel": f.label, "anzahl": f.count} for f in stats.by_origin()],
                "bereiche": [{"bereich": f.key, "titel": f.label, "anzahl": f.count} for f in stats.by_chunk()],
                "bereich_offen": stats.open_chunks(),
                "kategorien": self.categories(),
                "merkmale": [{"merkmal": f"{t.measure.key}:{seg.key}", "gruppe": t.measure.title, "titel": seg.title,
                              "anzahl": n} for t in stats.traits() for seg, n in t.segments],
            }
        return JsonResponse.of(data)

    def categories(self) -> list[dict]:
        """the catalogue of regeln/einstufung.toml: each main category, then its sub-categories (empty without one)"""
        rules = self.services.rules()
        result = []
        for main in () if rules is None else rules.categories:
            result.append({"kategorie": main.key, "titel": main.title})
            result += [{"kategorie": f"{main.key}/{sub.key}", "titel": rules.title(main.key, sub.key)}
                       for sub in main.subs]
        return result
