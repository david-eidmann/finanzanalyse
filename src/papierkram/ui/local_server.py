"""The HTTP server of 'papierkram ui': ThreadingHTTPServer on 127.0.0.1 only, daemon threads (a hanging browser
connection never keeps the process alive), the port held exclusively on Windows (SO_EXCLUSIVEADDRUSE: no other
local process can bind the same port and take requests away; SO_REUSEADDR stays off). The access guard is
built after the bind, because only then the port - and with it the one valid Host header - is known.

serve() runs in the main thread and polls every half second, so Ctrl+C (which Windows delivers only between
two polls) stops it promptly; stop() ends it from another thread. Either way the socket is closed and
serve() returns normally.

At most MAX_ACTIVE connections are handled at a time (one thread each); a connection beyond that gets the
quick BusyRefusal (503) from the accepting thread and is closed - nothing waits in a queue of its own. A
slot is free again at the latest after the head deadline (RequestHandler.HEAD_SECONDS), the database
deadline of the request (QueryDeadline) and the writing of the answer."""
from __future__ import annotations

import logging
import socket
import socketserver
import sys
import threading
from http.server import ThreadingHTTPServer

from .access_guard import AccessGuard
from .busy_refusal import BusyRefusal
from .request_handler import RequestHandler
from .router import Router
from .server_settings import ServerSettings
from .ui_error import UiError

log = logging.getLogger("papierkram.ui.server")


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = False
    allow_reuse_port = False
    POLL_SECONDS = 0.5
    MAX_ACTIVE = 32

    def __init__(self, settings: ServerSettings, router: Router):
        self.settings = settings
        self.router = router
        self._slots = threading.BoundedSemaphore(self.MAX_ACTIVE)
        self._active_lock = threading.Lock()
        self._active = 0
        try:
            super().__init__((ServerSettings.HOST, settings.port), RequestHandler)
        except OSError as e:
            raise UiError(f"Gunnar, der Port {settings.port} auf {ServerSettings.HOST} ist nicht frei "
                          f"({e.strerror or e}) - anderen mit --port wählen oder ohne --port starten.") from None
        self.guard = AccessGuard(settings.token, ServerSettings.HOST, self.port, router.methods())

    def server_bind(self) -> None:
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)
        # not HTTPServer.server_bind: its getfqdn() is a reverse DNS lookup that can take seconds on Windows
        self.server_name = ServerSettings.HOST
        self.server_port = self.port

    @property
    def port(self) -> int:
        return self.server_address[1]

    @property
    def url(self) -> str:
        return self.settings.url(self.port)

    def serve(self) -> bool:
        """serve until stop() or Ctrl+C; True when Ctrl+C ended it"""
        interrupted = False
        try:
            self.serve_forever(poll_interval=self.POLL_SECONDS)
        except KeyboardInterrupt:
            interrupted = True
        finally:
            self.server_close()
        log.info("server on port %s stopped%s", self.port, " (Ctrl+C)" if interrupted else "")
        return interrupted

    def stop(self) -> None:
        """from another thread: ends serve() (waits until its loop has left)"""
        self.shutdown()

    @property
    def active_requests(self) -> int:
        """connections being handled now (each in its own thread)"""
        with self._active_lock:
            return self._active

    def process_request(self, request, client_address) -> None:
        if not self._slots.acquire(blocking=False):
            log.warning("connection refused: %d requests are being handled already", self.MAX_ACTIVE)
            BusyRefusal.send(request)
            self.shutdown_request(request)
            return
        self._count(+1)
        try:
            super().process_request(request, client_address)     # starts the thread
        except BaseException:
            self._release()
            raise

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._release()

    def _release(self) -> None:
        self._count(-1)
        self._slots.release()

    def _count(self, step: int) -> None:
        with self._active_lock:
            self._active += step

    def handle_error(self, request, client_address) -> None:
        # the default prints a traceback to stderr; the handler already answers its own errors,
        # what arrives here is a broken connection or a bug in the handler itself
        log.warning("request from %s failed outside the handler", client_address[0], exc_info=True)
