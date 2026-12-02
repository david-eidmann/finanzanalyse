"""GET /api/statistik - the archive in numbers for the charts of the overview (StatisticsJson): categories by
papers and by importance, the quality measures (PaperTraits), the list 'nicht aufgenommen' per reason and the
page accounting of the scanner stacks. Aggregate SQL on this request's read-only connection; the scan store is
read after the connection is closed (files only, ScanBalance)."""
from __future__ import annotations

from ...documents.archive.archive_statistics import ArchiveStatistics
from ..json_response import JsonResponse
from ..response import Response
from ..route import Route
from ..scan_balance import ScanBalance
from ..statistics_json import StatisticsJson
from ..ui_request import UiRequest
from ..ui_services import UiServices


class StatisticsRoute(Route):
    pattern = "/api/statistik"

    def __init__(self, services: UiServices):
        super().__init__()
        self.services = services

    def handle(self, request: UiRequest) -> Response:
        builder = StatisticsJson(self.services.rules())
        with self.services.reader() as reader:
            stats = ArchiveStatistics(reader.repo, self.services.catalog())
            not_filed = self.services.not_filed.summary(reader.connection)
            data = builder.of(stats, not_filed, None)
        data["seiten"] = ScanBalance(self.services.data_dir).to_dict()
        return JsonResponse.of(data)
