"""One address the server answers: an HTTP method, a pattern matched against the whole decoded path
(named groups become UiRequest.params) and the query parameters it accepts - any other parameter is a
400 before the route runs. Subclasses implement handle(). A write action later is a Route with
method = "POST"; the handler and the guard stay as they are (the router tells the guard its methods)."""
from __future__ import annotations

import re

from .response import Response
from .ui_request import UiRequest


class Route:
    ID = r"(?P<id>[0-9a-f]{64})"    # a document id; nothing else ever names a document in a path

    method: str = "GET"
    pattern: str = ""               # regular expression for the whole path, e.g. r"/original/" + ID
    query_params: frozenset[str] = frozenset()

    def __init__(self):
        if not self.pattern.startswith("/"):
            raise ValueError(f"{type(self).__name__}: pattern must start with '/'")
        self._regex = re.compile(self.pattern)

    def match(self, path: str) -> dict[str, str] | None:
        found = self._regex.fullmatch(path)
        return None if found is None else found.groupdict()

    def handle(self, request: UiRequest) -> Response:
        raise NotImplementedError(f"{type(self).__name__}.handle")
