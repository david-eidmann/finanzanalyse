"""GET /api/nicht_aufgenommen - the index problems found at the start (documents that drop out of the index and
other findings) and the not-filed sources (placeholder until a later package provides them)."""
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
        return JsonResponse.of({"index": self.services.index_state.problems_dict(),
                                "quellen": self.services.not_filed.to_dict()})
