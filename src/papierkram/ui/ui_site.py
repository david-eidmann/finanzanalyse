"""The map of the site: the areas in the order the page shows them and the route table built from the core
routes (page, /api/app, originals) plus every area's routes. The one place where a new area or route is
plugged in (accounts, findings, Akten, write actions: a new UiArea line or a new Route in an area's list)."""
from __future__ import annotations

from .page import Page
from .router import Router
from .routes.app_route import AppRoute
from .routes.deadlines_route import DeadlinesRoute
from .routes.document_route import DocumentRoute
from .routes.documents_route import DocumentsRoute
from .routes.duplicates_route import DuplicatesRoute
from .routes.duplicates_start_route import DuplicatesStartRoute
from .routes.filter_route import FilterRoute
from .routes.not_filed_route import NotFiledRoute
from .routes.original_route import OriginalRoute
from .routes.overview_route import OverviewRoute
from .routes.page_route import PageRoute
from .routes.statistics_route import StatisticsRoute
from .ui_area import UiArea
from .ui_services import UiServices


class UiSite:
    def __init__(self, services: UiServices, page: Page):
        self.services = services
        self.page = page
        self.areas: list[UiArea] = [
            UiArea("uebersicht", "Übersicht", [OverviewRoute(services), StatisticsRoute(services)]),
            UiArea("suche", "Suche", [DocumentsRoute(services), FilterRoute(services), DocumentRoute(services)]),
            UiArea("fristen", "Fristen", [DeadlinesRoute(services)]),
            UiArea("dubletten", "Mögliche Dubletten", [DuplicatesRoute(services), DuplicatesStartRoute(services)]),
            UiArea("nicht_aufgenommen", "Nicht aufgenommen", [NotFiledRoute(services)]),
        ]

    def router(self) -> Router:
        core = [PageRoute(self.page), AppRoute(self.services, self.areas), OriginalRoute(self.services)]
        return Router(core + [route for area in self.areas for route in area.routes])
