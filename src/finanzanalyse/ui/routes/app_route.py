"""GET /api/app - what the page needs first: its title, today, the areas in order, the index state and how many
sources failed to get into the archive (the badge of 'Nicht aufgenommen'; None while the list does not exist)."""
from __future__ import annotations

from ..json_response import JsonResponse
from ..response import Response
from ..route import Route
from ..ui_area import UiArea
from ..ui_request import UiRequest
from ..ui_services import UiServices


class AppRoute(Route):
    pattern = "/api/app"
    TITLE = "Unterlagen"

    def __init__(self, services: UiServices, areas: list[UiArea]):
        super().__init__()
        self.services = services
        self.areas = areas

    def handle(self, request: UiRequest) -> Response:
        with self.services.reader() as reader:
            failed = self.services.not_filed.failed(reader.connection)
        return JsonResponse.of({"titel": self.TITLE, "heute": self.services.today().isoformat(),
                                "bereiche": [a.to_dict() for a in self.areas],
                                "index": self.services.index_state.summary_dict(),
                                "nicht_aufgenommen": {"gescheitert": failed}})
