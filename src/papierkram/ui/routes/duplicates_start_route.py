"""GET /api/dubletten/berechnen - starts the duplicates computation unless one runs, answers like /api/dubletten.
(A GET with an effect by design: it only starts a read-only computation in memory, nothing is written.)"""
from __future__ import annotations

from ..response import Response
from ..ui_request import UiRequest
from .duplicates_route import DuplicatesRoute


class DuplicatesStartRoute(DuplicatesRoute):
    pattern = "/api/dubletten/berechnen"

    def handle(self, request: UiRequest) -> Response:
        self.services.duplicates.start()
        return self.answer()
