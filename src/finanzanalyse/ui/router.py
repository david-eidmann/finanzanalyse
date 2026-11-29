"""The explicit route table: a path is answered only when exactly one route's pattern matches it
completely; everything else is a 404. Two routes for the same method and pattern are a bug."""
from __future__ import annotations

from .route import Route


class Router:
    def __init__(self, routes: list[Route]):
        self.routes: list[Route] = []
        for route in routes:
            self.add(route)

    def add(self, route: Route) -> None:
        for other in self.routes:
            if other.method == route.method and other.pattern == route.pattern:
                raise ValueError(f"route {route.method} {route.pattern} twice "
                                 f"({type(other).__name__}, {type(route).__name__})")
        self.routes.append(route)

    def methods(self) -> frozenset[str]:
        return frozenset(r.method for r in self.routes)

    def find(self, method: str, path: str) -> tuple[Route, dict[str, str]] | None:
        found = [(r, params) for r in self.routes if r.method == method
                 for params in [r.match(path)] if params is not None]
        if len(found) > 1:
            raise ValueError(f"{method} {path!r}: several routes match")
        return found[0] if found else None
