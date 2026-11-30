"""GET /api/nicht_aufgenommen - the index problems found at the start (documents that drop out of the index and
other findings) and the sources a run did not take into the archive (NotFiledSources, read on this request's
read-only connection; complete - the page filters and pages it)."""
from __future__ import annotations

from ..json_response import JsonResponse
from ..response import Response
from ..route import Route
from ..ui_request import UiRequest
from ..ui_services import UiServices


class NotFiledRoute(Route):
    pattern = "/api/nicht_aufgenommen"

    def __init__(self, services: UiServices):
        super().__init__()
        self.services = services

    def handle(self, request: UiRequest) -> Response:
        with self.services.reader() as reader:
            sources = self.services.not_filed.to_dict(reader.connection)
        return JsonResponse.of({"index": self.services.index_state.problems_dict(), "quellen": sources})
