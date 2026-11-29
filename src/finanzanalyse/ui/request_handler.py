"""One request (never SimpleHTTPRequestHandler - no file is ever opened from a request path):

1. the request target must be a plain path ('/...'); a percent-encoded path is refused (no route needs one,
   so encoded slashes and dots never reach the router),
2. the AccessGuard decides on Host, token and method (every method arrives here, also unknown ones),
3. the router looks for the route of the exact path (else 404), unknown query parameters are a 400,
4. the route answers; RequestError becomes {"fehler": text} with its status, any other exception a 500 with
   a generic text (the traceback goes to the log only),
5. every response - also the low-level protocol errors of BaseHTTPRequestHandler - carries SecurityHeaders.

The token never reaches the log: requests are logged as method and path without the query, at debug level.

Time: the request head must be complete within HEAD_SECONDS (RequestHeadReader), else the connection is
closed without an answer; writing the answer may wait 'timeout' per send."""
from __future__ import annotations

import io
import logging
import urllib.parse
from http.server import BaseHTTPRequestHandler

from .access_guard import AccessGuard
from .json_response import JsonResponse
from .request_error import RequestError
from .request_head_reader import RequestHeadReader
from .response import Response
from .security_headers import SecurityHeaders
from .ui_request import UiRequest

log = logging.getLogger("finanzanalyse.ui.request")


class RequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"     # one request per connection: nothing lingers when the server stops
    timeout = 30                      # per send of the answer (the head has its own deadline)
    HEAD_SECONDS = 10                 # request line and headers, all of them, within this time
    MAX_QUERY_FIELDS = 64
    NOT_FOUND = "Diese Adresse gibt es nicht."
    INTERNAL = "Interner Fehler - Einzelheiten stehen im Log (finanzanalyse.log)."

    def __getattr__(self, name: str):
        # BaseHTTPRequestHandler calls do_<METHOD>; every method, known or not, goes through the guard
        if name.startswith("do_"):
            return self._dispatch
        raise AttributeError(name)

    def setup(self) -> None:
        super().setup()
        self.rfile.close()        # the plain socket file of the base class: replaced by one with a deadline
        self.rfile = io.BufferedReader(RequestHeadReader(self.connection, self.HEAD_SECONDS))

    # --- dispatch -------------------------------------------------------------------------------------
    def _dispatch(self) -> None:
        try:
            response = self._answer()
        except Exception:  # noqa: BLE001 - a bug in a route: generic answer, details only in the log
            log.exception("%s %s failed", self.command, self._safe_path())
            response = JsonResponse.error(500, self.INTERNAL)
        self._send(response)

    def _answer(self) -> Response:
        target = urllib.parse.urlsplit(self.path)
        if not self.path.startswith("/") or target.scheme or target.netloc or target.fragment:
            return Response.text(400, "Ungültige Anfrage.")
        try:
            query = urllib.parse.parse_qs(target.query, keep_blank_values=True,
                                          max_num_fields=self.MAX_QUERY_FIELDS)
        except ValueError:
            return Response.text(400, "Ungültige Anfrage.")
        tokens = query.pop(AccessGuard.TOKEN_PARAM, []) + (self.headers.get_all(AccessGuard.TOKEN_HEADER) or [])
        refusal = self.server.guard.check(self.command, self.headers.get_all("Host") or [], tokens)
        if refusal is not None:
            return refusal
        if "%" in target.path:
            return JsonResponse.error(404, self.NOT_FOUND)
        found = self.server.router.find(self.command, target.path)
        if found is None:
            return JsonResponse.error(404, self.NOT_FOUND)
        route, params = found
        unknown = sorted(set(query) - route.query_params)
        if unknown:
            return JsonResponse.error(400, "Unbekannte(r) Parameter: " + ", ".join(n[:30] for n in unknown[:5]))
        try:
            return route.handle(UiRequest(self.command, target.path, params, query))
        except RequestError as e:
            return JsonResponse.error(e.status, e.text)

    # --- writing ----------------------------------------------------------------------------------------
    def _send(self, response: Response) -> None:
        if getattr(self, "request_version", "HTTP/0.9") == "HTTP/0.9":
            # an error before the version was read (or a bare 'GET /'): still a status line and the
            # security headers - the base class would send the body alone
            self.request_version = self.protocol_version
        try:
            self.connection.settimeout(self.timeout)    # the head reader left its remaining time there
            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            self.send_header("Content-Length", str(len(response.body)))
            for name, value in (*SecurityHeaders.for_response(response), *response.headers):
                self.send_header(name, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(response.body)
        except ConnectionError as e:
            log.debug("%s %s: client went away (%s)", self.command, self._safe_path(), type(e).__name__)
        self.close_connection = True

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """protocol errors of the base class (bad request line, too long, bad version): plain text with the
        security headers instead of the base class's HTML page that echoes the request"""
        log.debug("protocol error %s", code)
        self.close_connection = True
        self._send(Response.text(code, "Ungültige Anfrage."))

    # --- logging: never the query (it carries the token) ------------------------------------------------
    def version_string(self) -> str:
        return "Unterlagen"

    def log_request(self, code="-", size="-") -> None:
        log.debug("%s %s -> %s", getattr(self, "command", "-"), self._safe_path(), getattr(code, "value", code))

    def log_error(self, format: str, *args) -> None:
        log.debug("%s %s: request error", getattr(self, "command", "-"), self._safe_path())

    def log_message(self, format: str, *args) -> None:
        log.debug("%s %s", getattr(self, "command", "-"), self._safe_path())

    def _safe_path(self) -> str:
        path = getattr(self, "path", "") or ""
        cut = len(path)
        for mark in ("?", "#", "%3f", "%3F", "%23"):
            index = path.find(mark)
            if index >= 0:
                cut = min(cut, index)
        return path[:cut][:200] or "-"
