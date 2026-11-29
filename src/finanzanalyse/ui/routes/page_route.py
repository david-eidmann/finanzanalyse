"""GET / - the page, with a fresh CSP nonce per response."""
from __future__ import annotations

import secrets

from ..page import Page
from ..response import Response
from ..route import Route
from ..ui_request import UiRequest


class PageRoute(Route):
    pattern = "/"

    def __init__(self, page: Page):
        super().__init__()
        self.page = page

    def handle(self, request: UiRequest) -> Response:
        nonce = secrets.token_urlsafe(18)
        return Response(200, self.page.render(nonce), "text/html; charset=utf-8", "page", nonce=nonce)
