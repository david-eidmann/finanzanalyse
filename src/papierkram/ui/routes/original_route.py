"""GET /original/<id> - the bytes of a document's original (never a sidecar, never a file outside the archive;
OriginalFile). The database connection is closed before the file is read and sent."""
from __future__ import annotations

from ..original_file import OriginalFile
from ..response import Response
from ..route import Route
from ..ui_request import UiRequest
from ..ui_services import UiServices


class OriginalRoute(Route):
    pattern = "/original/" + Route.ID

    def __init__(self, services: UiServices):
        super().__init__()
        self.services = services

    def handle(self, request: UiRequest) -> Response:
        with self.services.reader() as reader:
            original = OriginalFile.locate(reader, request.params["id"])
        return original.response()
