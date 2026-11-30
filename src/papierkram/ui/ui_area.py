"""One area of the page (Übersicht, Suche, Fristen, ...): its key (the page's hash route), its title and
the routes that feed it. /api/app lists the areas in order; a new area (accounts, findings, Akten) is a
new UiArea in UiSite with its own Route classes - nothing else changes."""
from __future__ import annotations

from .route import Route


class UiArea:
    def __init__(self, key: str, title: str, routes: list[Route] | None = None):
        self.key = key
        self.title = title
        self.routes: list[Route] = list(routes or [])

    def to_dict(self) -> dict:
        return {"key": self.key, "titel": self.title}
