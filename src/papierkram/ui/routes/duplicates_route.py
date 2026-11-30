"""GET /api/dubletten - the state of the duplicates computation, the existing version groups and invalid links
(cheap, VersionListing without its report) and the result if there is one. Never starts the computation."""
from __future__ import annotations

from ...documents.versions.version_listing import VersionListing
from ..duplicates_json import DuplicatesJson
from ..json_response import JsonResponse
from ..paper_json import PaperJson
from ..response import Response
from ..route import Route
from ..ui_request import UiRequest
from ..ui_services import UiServices


class DuplicatesRoute(Route):
    pattern = "/api/dubletten"

    def __init__(self, services: UiServices):
        super().__init__()
        self.services = services

    def handle(self, request: UiRequest) -> Response:
        return self.answer()

    def answer(self) -> Response:
        state = self.services.duplicates.state
        with self.services.reader() as reader:
            listing = VersionListing(reader.repo)
            data = DuplicatesJson(PaperJson(self.services.today())).of(
                state, reader.repo.index_stamp(), listing.groups(), listing.invalid())
        return JsonResponse.of(data)
