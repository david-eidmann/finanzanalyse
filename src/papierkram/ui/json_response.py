"""JSON answers of the routes: UTF-8, no ASCII escaping, errors as {"fehler": "<German text>"}."""
from __future__ import annotations

import json

from .response import Response


class JsonResponse:
    CONTENT_TYPE = "application/json; charset=utf-8"

    @classmethod
    def of(cls, data, status: int = 200) -> Response:
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return Response(status, body, cls.CONTENT_TYPE, "json")

    @classmethod
    def error(cls, status: int, text: str) -> Response:
        return cls.of({"fehler": text}, status)
