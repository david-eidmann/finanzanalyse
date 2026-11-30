"""GET /api/fristen?alle=0|1&stichtag=JJJJ-MM-TT - exactly what 'papierkram dokumente fristen [--alle] [--stichtag]'
lists, in the same order (DeadlineList over ArchiveRepository.dated_papers)."""
from __future__ import annotations

from ...documents.archive.deadline_list import DeadlineList
from ..deadline_json import DeadlineJson
from ..json_response import JsonResponse
from ..response import Response
from ..route import Route
from ..ui_request import UiRequest
from ..ui_services import UiServices


class DeadlinesRoute(Route):
    pattern = "/api/fristen"
    query_params = frozenset({"alle", "stichtag"})

    def __init__(self, services: UiServices):
        super().__init__()
        self.services = services

    def handle(self, request: UiRequest) -> Response:
        everything = request.flag("alle")
        day = request.day("stichtag", self.services.today())
        with self.services.reader() as reader:
            entries = DeadlineList.of(reader.repo.dated_papers(), day, include_closed=everything)
        return JsonResponse.of({"stichtag": day.isoformat(),
                                "zahlen": {**DeadlineJson.counts(entries), "gesamt": len(entries)},
                                "eintraege": DeadlineJson.many(entries)})
