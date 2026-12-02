"""GET /api/dokumente - search and list, paged (PaperQuery: each paper once, a hit in a version shows the main
with 'gefunden_in_fassung'; only the page's documents are loaded, excerpts only for the page).

Parameters (all optional): q, tag (repeatable, the facet key, AND, includes what it umfasst), akte, absender
(the sender facet key), jahr, von, bis, herkunft (mail|datei|eingang|scan|ohne), bereich (a chunk abbreviation
as /api/filter names it, case-insensitive; 'offen': the papers whose separator slip is not scanned yet), frist=1,
zu_tun=1,
wichtig_ab (1..10: importance at least), kategorie ('haupt' or 'haupt/unter', keys of regeln/einstufung.toml;
a main category includes its sub-categories), merkmal (a quality measure 'measure:segment' of PaperTraits, e.g.
'abschrift:kopf', decided on the main document - what /api/statistik counts),
status (offen|ueberfaellig|erledigt), sort (relevanz|datum_ab|datum_auf|eingang_ab|wichtigkeit_ab), seite (1..), groesse (10..100).
q has at most MAX_TEXT characters (and FtsExpression allows 12 distinct words); the excerpts of the page are cut
within UiServices.snippet_seconds (SnippetBudget) - a hit after that comes without one ("ausschnitt": null)."""
from __future__ import annotations

import datetime as dt

from ...documents.archive.paper_filter import PaperFilter
from ...documents.archive.paper_query import PaperQuery
from ...documents.archive.snippet_budget import SnippetBudget
from ...documents.documents_error import DocumentsError
from ..json_response import JsonResponse
from ..paper_json import PaperJson
from ..request_error import RequestError
from ..response import Response
from ..route import Route
from ..ui_request import UiRequest
from ..ui_services import UiServices


class DocumentsRoute(Route):
    pattern = "/api/dokumente"
    query_params = frozenset({"q", "tag", "akte", "absender", "jahr", "von", "bis", "herkunft", "frist", "zu_tun",
                              "status", "sort", "seite", "groesse", "bereich", "wichtig_ab", "kategorie", "merkmal"})
    CHUNK_OPEN = "offen"        # bereich=offen: the papers whose separator slip is not scanned yet
    SORTS = {"relevanz": "relevance", "datum_ab": "date_desc", "datum_auf": "date_asc", "eingang_ab": "received_desc",
             "wichtigkeit_ab": "importance_desc"}
    PAGE_SIZE, MIN_SIZE, MAX_SIZE, MAX_PAGE = 25, 10, 100, 100_000
    MAX_TEXT = 200

    def __init__(self, services: UiServices):
        super().__init__()
        self.services = services

    def handle(self, request: UiRequest) -> Response:
        today = self.services.today()
        sort = self.sort(request.one("sort"))
        size = request.number("groesse", self.PAGE_SIZE, self.MIN_SIZE, self.MAX_SIZE)
        page_no = request.number("seite", 1, 1, self.MAX_PAGE)
        tags = [t for t in request.all("tag") if t.strip()]
        text = request.one("q", "") or ""
        if len(text) > self.MAX_TEXT:
            raise RequestError(400, f"Gunnar, der Suchtext ist zu lang ({len(text)} Zeichen, höchstens {self.MAX_TEXT}).")
        papers = PaperJson(today, self.services.rules())
        with self.services.reader() as reader:
            try:
                page = PaperQuery(reader.repo, self.services.catalog()).run(
                    text=text, tags=tags, paper_filter=self.paper_filter(request),
                    state=request.one("status") or None, sort=sort, offset=(page_no - 1) * size, limit=size,
                    today=today, snippet_budget=SnippetBudget(self.services.snippet_seconds))
            except DocumentsError as e:
                raise RequestError.bad_value(e) from None
            hits = [{**papers.of(h.document),
                     "ausschnitt": [{"text": text, "treffer": hit} for text, hit in h.snippet_parts] or None,
                     "gefunden_in_fassung": h.found_in or None} for h in page.hits]
        search = None if page.search is None else {
            "stufe": page.search.step, "stufe_text": page.search.step_label, "versucht": list(page.search.tried),
            "filter": list(page.filter_notes)}
        return JsonResponse.of({"gesamt": page.total, "seite": page_no, "seiten": page.pages, "groesse": size,
                                "sort": self.german_sort(page.sort), "suche": search, "treffer": hits})

    def paper_filter(self, request: UiRequest) -> PaperFilter:
        date_from, date_to = request.day("von"), request.day("bis")
        year = request.one("jahr")
        if year is not None:
            number = request.number("jahr", 0, 1900, 2999)
            start, end = dt.date(number, 1, 1), dt.date(number, 12, 31)
            date_from = max(date_from, start) if date_from else start
            date_to = min(date_to, end) if date_to else end
        chunk = (request.one("bereich", "") or "").strip()
        category = (request.one("kategorie", "") or "").strip().casefold()
        rules = self.services.rules()
        if category and rules is not None and not rules.known(*category.partition("/")[::2]):
            raise RequestError(400, f"Kategorie {category[:40]!r} gibt es nicht (erlaubt: {', '.join(rules.pairs())}).")
        return PaperFilter(importance_from=request.number("wichtig_ab", 0, 1, 10) or None, category=category,
                           trait=request.one("merkmal", "") or "",
                           akte=request.one("akte", "") or "", sender_key=request.one("absender", "") or "",
                           date_from=date_from, date_to=date_to, origin=request.one("herkunft", "") or "",
                           has_deadline=request.flag("frist"), needs_action=request.flag("zu_tun"),
                           chunk="" if chunk == self.CHUNK_OPEN else chunk, chunk_open=chunk == self.CHUNK_OPEN)

    def sort(self, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        if value not in self.SORTS:
            raise RequestError(400, f"Sortierung {value[:20]!r} gibt es nicht (erlaubt: {', '.join(self.SORTS)}).")
        return self.SORTS[value]

    def german_sort(self, sort: str) -> str:
        return next(k for k, v in self.SORTS.items() if v == sort)
