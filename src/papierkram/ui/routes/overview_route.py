"""GET /api/uebersicht - numbers of the archive (ArchiveStatistics: aggregate SQL, no transcript), the newest
papers, the open deadlines (overdue and earliest first) and what the transcriptions cost (ArchiveCost)."""
from __future__ import annotations

from ...documents.archive.archive_statistics import ArchiveStatistics
from ..deadline_json import DeadlineJson
from ..json_response import JsonResponse
from ..paper_json import PaperJson
from ..response import Response
from ..route import Route
from ..ui_request import UiRequest
from ..ui_services import UiServices


class OverviewRoute(Route):
    pattern = "/api/uebersicht"
    TOP_TAGS, TOP_SENDERS, NEWEST, TO_DO = 30, 20, 10, 10
    COST_NOTE = ("Obergrenze, geschätzt aus den Tokens im Index: zwischengespeicherte Eingaben zum vollen Preis, "
                 "fehlgeschlagene Aufrufe fehlen.")

    def __init__(self, services: UiServices):
        super().__init__()
        self.services = services

    def handle(self, request: UiRequest) -> Response:
        today = self.services.today()
        papers = PaperJson(today, self.services.rules())
        with self.services.reader() as reader:
            stats = ArchiveStatistics(reader.repo, self.services.catalog())
            totals = stats.totals()
            entries = reader.repo.open_deadlines(today)
            senders = stats.by_sender()
            cost = reader.cost
            usd = cost.total()
            data = {
                "zahlen": {"papiere": totals.papers, "dateien": totals.files, "fassungen": totals.versions,
                           "seiten": totals.pages, **DeadlineJson.counts(entries)},
                "nach_jahr": [{"jahr": int(f.key), "anzahl": f.count} for f in stats.by_year()],
                "nach_tag": [{"tag": f.label, "key": f.key, "anzahl": f.count, "beschreibung": f.description}
                             for f in stats.by_tag()[:self.TOP_TAGS]],
                "nach_absender": [{"absender": f.label, "key": f.key, "anzahl": f.count}
                                  for f in senders[:self.TOP_SENDERS]],
                "absender_gesamt": len(senders),
                "nach_akte": [{"akte": f.key, "anzahl": f.count} for f in stats.by_akte()],
                "ohne_akte": stats.without_akte(),
                "nach_herkunft": [{"art": f.key, "titel": f.label, "anzahl": f.count} for f in stats.by_origin()],
                "neueste": papers.many(stats.newest(self.NEWEST)),
                "zu_tun": DeadlineJson.many(self.to_do(entries)[:self.TO_DO]),
                "zu_tun_gesamt": len(entries),
                "kosten": {"usd": f"{usd:.2f}", "hinweis": self.COST_NOTE, "ohne_preis": list(cost.unpriced),
                           "api_dateien": totals.api_files, "lokal_dateien": totals.local_files,
                           "input_tokens": totals.input_tokens, "output_tokens": totals.output_tokens},
            }
        return JsonResponse.of(data)

    @staticmethod
    def to_do(entries):
        """overdue first, then by date (undated last) - the list's own order within each group"""
        return sorted(entries, key=lambda e: not e.overdue)
