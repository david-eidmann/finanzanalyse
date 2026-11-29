"""Test base for the ui: an initialised temporary data dir with an archive (ArchiveCase), a real LocalServer on
127.0.0.1 port 0 serving in a background thread, and a raw HTTP client that can send any method, Host header
and request path. Pages are a small stand-in (the real page.html is written separately)."""
import datetime as dt
import http.client
import threading

from documents.archive.archive_case import ArchiveCase
from finanzanalyse.documents.archive.tag_catalog import TagCatalog
from finanzanalyse.ui.index_state import IndexState
from finanzanalyse.ui.local_server import LocalServer
from finanzanalyse.ui.page import Page
from finanzanalyse.ui.server_settings import ServerSettings
from finanzanalyse.ui.ui_services import UiServices
from finanzanalyse.ui.ui_site import UiSite

STAND_IN_PAGE = ("<!doctype html><html lang=\"de\"><head><meta charset=\"utf-8\"><title>Unterlagen</title>"
                 "<style nonce>body { margin: 0 }</style></head><body><main id=\"app\"></main>"
                 "<script nonce>document.getElementById('app').textContent = 'Unterlagen';</script></body></html>")
TODAY = dt.date(2026, 11, 29)
TOKEN = "Testtoken-nur-fuer-Tests-0123456789abcdef"
CATALOG = TagCatalog.from_data({"tag": [
    {"name": "arbeit", "beschreibung": "Berufliches", "umfasst": ["gärtnerei", "firma"]},
    {"name": "gärtnerei", "beschreibung": "eigener Betrieb", "umfasst": ["pflanzen"]},
    {"name": "pflanzen", "beschreibung": "Pflanzeneinkauf"},
    {"name": "firma", "beschreibung": "Arbeitgeber"},
    {"name": "rechnung", "beschreibung": "Rechnung", "verwandt": ["mahnung"]},
    {"name": "mahnung", "beschreibung": "Mahnung"},
    {"name": "erledigt", "beschreibung": "abgehakt"},
    {"name": "bezahlt", "beschreibung": "bezahlt"},
]})


class UiCase(ArchiveCase):
    def page(self) -> Page:
        return Page(STAND_IN_PAGE)

    def index_state(self) -> IndexState:
        return IndexState(dt.datetime(2026, 11, 29, 10, 0, 0))

    def start_server(self, state: IndexState | None = None, extra_routes=(), data_dir=None, catalog=None,
                     **service_options) -> LocalServer:
        """the site on a real server, port 0; stopped by a cleanup; service_options: further UiServices fields"""
        self.ctx.close()
        services = UiServices(data_dir or self.ctx.data_dir, state or self.index_state(),
                              catalog or (lambda: CATALOG), lambda: TODAY, **service_options)
        self.services = services
        router = UiSite(services, self.page()).router()
        for route in extra_routes:
            router.add(route)
        server = LocalServer(ServerSettings(port=0, token=TOKEN), router)
        server.POLL_SECONDS = 0.05      # a quicker stop in the cleanup
        thread = threading.Thread(target=server.serve, daemon=True)
        thread.start()

        def stop():
            server.stop()
            thread.join(5)
            services.duplicates.cancel()
        self.addCleanup(stop)
        self.server = server
        return server

    def request(self, path: str, method: str = "GET", token: bool | str = True, host: str | None = None,
                headers: dict | None = None):
        """(status, headers as a list of pairs, body bytes); token True = '?t=<token>' appended to the path,
        a str = that value as query token, False = none"""
        if token is True:
            path += ("&" if "?" in path else "?") + "t=" + TOKEN
        elif token:
            path += ("&" if "?" in path else "?") + "t=" + token
        conn = http.client.HTTPConnection(ServerSettings.HOST, self.server.port, timeout=10)
        try:
            conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            conn.putheader("Host", host if host is not None else f"127.0.0.1:{self.server.port}")
            for name, value in (headers or {}).items():
                conn.putheader(name, value)
            conn.endheaders()
            response = conn.getresponse()
            return response.status, response.getheaders(), response.read()
        finally:
            conn.close()

    @staticmethod
    def header(headers, name: str) -> str | None:
        values = [v for n, v in headers if n.lower() == name.lower()]
        return values[0] if values else None
