"""GET /api/filter - the complete choices of the search filters with their paper counts (ArchiveStatistics).
'key' of a tag or sender is what /api/dokumente takes as 'tag' / 'absender'; 'bereiche' the chunk labels
present ('bereich' is what /api/dokumente takes), 'bereich_offen' the papers whose slip is not scanned yet."""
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
            }
        return JsonResponse.of(data)
