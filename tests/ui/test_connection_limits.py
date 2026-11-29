"""Connection limits of the server (security review, finding 2), with raw sockets: a client dripping its request
head is cut off at the head deadline; with MAX_ACTIVE stalled connections the next one gets a quick 503 with the
security headers, and once the stalled ones are cut off a normal request with the token works again."""
import socket
import time
from unittest import mock

from finanzanalyse.ui.local_server import LocalServer
from finanzanalyse.ui.request_handler import RequestHandler
from ui.ui_case import TOKEN, UiCase


class ConnectionLimitsTest(UiCase):
    def setUp(self):
        super().setUp()
        self.index().refresh()

    def connect(self) -> socket.socket:
        sock = socket.create_connection(("127.0.0.1", self.server.port), timeout=10)
        self.addCleanup(sock.close)
        return sock

    def wait_for(self, condition, seconds: float) -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if condition():
                return True
            time.sleep(0.02)
        return condition()

    @staticmethod
    def closed_by_server(sock: socket.socket) -> bool:
        try:
            return sock.recv(1024) == b""
        except ConnectionError:
            return True

    def test_the_limits_are_the_agreed_ones(self):
        self.assertEqual((LocalServer.MAX_ACTIVE, RequestHandler.HEAD_SECONDS), (32, 10))

    def test_a_dripping_client_is_cut_off_at_the_head_deadline(self):
        with mock.patch.object(RequestHandler, "HEAD_SECONDS", 1.0):
            self.start_server()
            sock = self.connect()
            started = time.monotonic()
            sock.sendall(f"GET /api/app?t={TOKEN} HTTP/1.1\r\n".encode())
            cut = None
            for n in range(40):                     # one header line every 0.2 s: 8 s if nobody stopped it
                try:
                    sock.sendall(f"X-Tropfen-{n}: 1\r\n".encode())
                except ConnectionError:
                    cut = time.monotonic() - started
                    break
                time.sleep(0.2)
                sock.settimeout(0.01)
                try:
                    if sock.recv(1024) == b"":
                        cut = time.monotonic() - started
                        break
                except TimeoutError:
                    pass
                except ConnectionError:
                    cut = time.monotonic() - started
                    break
            self.assertIsNotNone(cut, "the dripping connection was never closed")
            self.assertGreaterEqual(cut, 0.9)
            self.assertLess(cut, 2.5)
            self.assertTrue(self.wait_for(lambda: self.server.active_requests == 0, 2))

    def test_beyond_32_requests_a_quick_503_and_service_again_afterwards(self):
        with mock.patch.object(RequestHandler, "HEAD_SECONDS", 3.0):
            self.start_server()
            stalled = [self.connect() for _ in range(LocalServer.MAX_ACTIVE)]
            self.assertTrue(self.wait_for(lambda: self.server.active_requests == LocalServer.MAX_ACTIVE, 2.5),
                            self.server.active_requests)
            extra = self.connect()
            started = time.monotonic()
            extra.sendall(f"GET /api/app?t={TOKEN} HTTP/1.1\r\nHost: 127.0.0.1:{self.server.port}\r\n\r\n".encode())
            answer = b""
            while True:
                chunk = extra.recv(4096)
                if not chunk:
                    break
                answer += chunk
            self.assertLess(time.monotonic() - started, 1.0)
            self.assertTrue(answer.startswith(b"HTTP/1.0 503 "), answer[:100])
            self.assertIn(b"X-Content-Type-Options: nosniff", answer)
            self.assertIn(b"Content-Security-Policy: default-src 'none'; frame-ancestors 'none'", answer)
            self.assertIn("zu viele Anfragen".encode(), answer)
            self.assertEqual(self.server.active_requests, LocalServer.MAX_ACTIVE)

            self.assertTrue(self.wait_for(lambda: self.server.active_requests == 0, 5), self.server.active_requests)
            for sock in stalled:
                sock.settimeout(2)
                self.assertTrue(self.closed_by_server(sock))
            status, _, _ = self.request("/api/app")
            self.assertEqual(status, 200)
