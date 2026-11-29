"""Every security rule of the design (section 3) against a real server on 127.0.0.1, port 0."""
import logging
import socket
import unittest

from finanzanalyse.ui.json_response import JsonResponse
from finanzanalyse.ui.route import Route
from finanzanalyse.ui.security_headers import SecurityHeaders
from ui.ui_case import TOKEN, UiCase

PDF = b"%PDF-1.4 erfundenes Testdokument fuer die Seite\n"


class BoomRoute(Route):
    """a route with a bug: its exception text must never reach the browser"""
    pattern = "/api/kaputt"

    def handle(self, request):
        raise RuntimeError("geheimer Pfad C:/intern/finanz.db und Stacktrace")


class EchoRoute(Route):
    pattern = "/api/echo"
    query_params = frozenset({"a"})

    def handle(self, request):
        return JsonResponse.of({"a": request.all("a")})


class ServerSecurityTest(UiCase):
    def setUp(self):
        super().setUp()
        self.doc = self.put(PDF, name="Scan_0001.pdf")
        self.sha = self.doc.sha256
        self.index().refresh()
        self.start_server(extra_routes=[BoomRoute(), EchoRoute()])

    # --- binding ---------------------------------------------------------------------------------------
    def test_listens_on_loopback_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertNotEqual(self.server.port, 0)

    def test_port_cannot_be_bound_twice(self):
        other = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.addCleanup(other.close)
        with self.assertRaises(OSError):
            other.bind(("127.0.0.1", self.server.port))

    # --- token -----------------------------------------------------------------------------------------
    def test_missing_token_is_403_for_every_route(self):
        for path in ("/", "/api/app", "/api/nicht_aufgenommen", f"/original/{self.sha}", "/gibtesnicht"):
            status, headers, body = self.request(path, token=False)
            self.assertEqual(status, 403, path)
            self.assertEqual(self.header(headers, "Content-Type"), "text/plain; charset=utf-8")
            self.assertNotIn(PDF, body)
            self.assertLess(len(body), 200)

    def test_wrong_token_is_403(self):
        for token in ("falsch", TOKEN + "x", TOKEN[:-1], "", TOKEN.upper()):
            self.assertEqual(self.request("/api/app", token=token)[0], 403, token)

    def test_a_second_wrong_token_beside_the_right_one_is_403(self):
        self.assertEqual(self.request(f"/api/app?t={TOKEN}&t=falsch", token=False)[0], 403)
        self.assertEqual(self.request("/api/app", headers={"X-Archiv-Token": "falsch"})[0], 403)

    def test_token_in_header_is_accepted(self):
        status, _, _ = self.request("/api/app", token=False, headers={"X-Archiv-Token": TOKEN})
        self.assertEqual(status, 200)
        self.assertEqual(self.request("/api/app", token=False, headers={"X-Archiv-Token": "falsch"})[0], 403)

    def test_token_is_not_a_route_parameter(self):
        status, _, body = self.request("/api/echo?a=1")
        self.assertEqual(status, 200)
        self.assertEqual(body, b'{"a":["1"]}')

    # --- host ------------------------------------------------------------------------------------------
    def test_wrong_host_is_403_even_with_token(self):
        port = self.server.port
        for host in ("localhost:%d" % port, "127.0.0.1", "127.0.0.1:1", "evil.example:%d" % port,
                     "127.0.0.1:%d.evil.example" % port, "[::1]:%d" % port, ""):
            self.assertEqual(self.request("/api/app", host=host)[0], 403, host)

    def test_two_host_headers_are_403(self):
        status, _, _ = self.request("/api/app", headers={"Host": f"127.0.0.1:{self.server.port}"})
        self.assertEqual(status, 403)

    # --- methods ---------------------------------------------------------------------------------------
    def test_every_other_method_is_405_with_allow_get(self):
        for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS", "HEAD", "TRACE", "FOO"):
            status, headers, _ = self.request("/api/app", method=method)
            self.assertEqual(status, 405, method)
            self.assertEqual(self.header(headers, "Allow"), "GET", method)

    def test_other_methods_without_token_learn_nothing(self):
        status, headers, _ = self.request("/api/app", method="OPTIONS", token=False,
                                          headers={"Origin": "http://evil.example",
                                                   "Access-Control-Request-Method": "GET"})
        self.assertEqual(status, 403)
        self.assertIsNone(self.header(headers, "Allow"))

    # --- paths -----------------------------------------------------------------------------------------
    def test_path_tricks_are_404(self):
        sha = self.sha
        tricks = ["/original/../../finanz.db", "/original/../finanz.db", "/../finanz.db", "/finanz.db",
                  f"/original/{sha}.md", f"/original/{sha}.pdf", f"/original/{sha}/", f"/original/{sha.upper()}",
                  f"/original/{sha[:8]}", "/original/" + "g" * 64, f"/original/{sha}/../../finanz.db",
                  "/original/%2e%2e/%2e%2e/finanz.db", "/original/..%2f..%2ffinanz.db", "/api%2fapp",
                  "/%61pi/app", f"/original/{sha}%2emd", f"/original/{sha}%00", "/original/..\\..\\finanz.db",
                  "/dokumente/2026/" + self.doc.original_path.name, "/api/app/", "//original/..//finanz.db", "/API/APP"]
        for path in tricks:
            status, _, body = self.request(path)
            self.assertIn(status, (400, 404), path)
            self.assertNotIn(PDF, body, path)
            self.assertNotIn(b"SQLite", body, path)

    def test_absolute_request_target_is_refused(self):
        status, _, _ = self.request(f"http://127.0.0.1:{self.server.port}/api/app")
        self.assertEqual(status, 400)

    def test_the_original_itself_is_served(self):
        status, headers, body = self.request(f"/original/{self.sha}")
        self.assertEqual(status, 200)
        self.assertEqual(body, PDF)

    def test_original_whose_index_path_points_outside_the_archive_is_404(self):
        outside = self.tmp / "geheim.pdf"
        outside.write_bytes(b"%PDF-1.4 ausserhalb")
        for bad in ("finanz.db", "dokumente/../finanz.db", "dokumente/2026/../../settings.toml", "dokumente",
                    outside.as_posix(), "../geheim.pdf"):
            with self.subTest(path=bad), self.assertLogs("finanzanalyse.ui", logging.DEBUG):
                self.set_index_path(bad)
                status, _, body = self.request(f"/original/{self.sha}")
                self.assertEqual(status, 404)
                self.assertNotIn(b"SQLite", body)
                self.assertNotIn(b"ausserhalb", body)

    def test_sidecar_is_never_served(self):
        sidecar = self.doc.sidecar_path
        self.set_index_path(self.store.index_path(sidecar))
        with self.assertLogs("finanzanalyse.ui", logging.WARNING):
            status, _, body = self.request(f"/original/{self.sha}")
        self.assertEqual(status, 404)
        self.assertNotIn(sidecar.read_bytes()[:40], body)

    def set_index_path(self, path: str) -> None:
        import sqlite3
        with sqlite3.connect(self.ctx.data_dir.db_path) as con:
            con.execute("UPDATE document SET path = ? WHERE sha256 = ?", (path, self.sha))
        con.close()

    # --- headers ---------------------------------------------------------------------------------------
    def test_security_headers_and_no_cors_on_every_response_type(self):
        cases = {
            "page": self.request("/"),
            "json": self.request("/api/app"),
            "json 404": self.request("/gibtesnicht"),
            "json 400": self.request("/api/app?unbekannt=1"),
            "text 403": self.request("/api/app", token=False),
            "text 405": self.request("/api/app", method="POST"),
            "original": self.request(f"/original/{self.sha}"),
            "protocol error": self.raw(b"GET /api/app HTTP/9.9\r\n\r\n"),
        }
        with self.assertLogs("finanzanalyse.ui", logging.ERROR):
            cases["json 500"] = self.request("/api/kaputt")
        for name, (status, headers, _) in cases.items():
            with self.subTest(name):
                for header, value in SecurityHeaders.COMMON:
                    self.assertEqual(self.header(headers, header), value)
                csp = self.header(headers, "Content-Security-Policy")
                self.assertTrue(csp.startswith("default-src 'none';"), csp)
                self.assertIn("frame-ancestors", csp)
                self.assertEqual([n for n, _ in headers if n.lower().startswith("access-control-")], [])
                self.assertEqual(self.header(headers, "Server"), "Unterlagen")
        self.assertEqual(self.header(cases["original"][1], "Content-Security-Policy"),
                         "default-src 'none'; frame-ancestors 'self'")
        self.assertEqual(self.header(cases["json"][1], "Content-Security-Policy"),
                         "default-src 'none'; frame-ancestors 'none'")

    def test_page_csp_carries_a_fresh_nonce_that_is_in_the_page(self):
        nonces = []
        for _ in range(2):
            _, headers, body = self.request("/")
            csp = self.header(headers, "Content-Security-Policy")
            nonce = csp.split("'nonce-", 1)[1].split("'", 1)[0]
            self.assertIn(f"script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'", csp)
            for part in ("img-src 'self'", "frame-src 'self'", "connect-src 'self'", "base-uri 'none'",
                         "form-action 'none'", "frame-ancestors 'none'"):
                self.assertIn(part, csp)
            self.assertIn(f'<script nonce="{nonce}">'.encode(), body)
            self.assertIn(f'<style nonce="{nonce}">'.encode(), body)
            nonces.append(nonce)
        self.assertNotEqual(nonces[0], nonces[1])

    def test_protocol_error_is_plain_text_without_echo(self):
        status, headers, body = self.raw(b"GET /<script>alert(1)</script> HTTP/9.9\r\n\r\n")
        self.assertEqual(status, 505)
        self.assertEqual(self.header(headers, "Content-Type"), "text/plain; charset=utf-8")
        self.assertNotIn(b"<script>", body)

    # --- errors and log --------------------------------------------------------------------------------
    def test_500_has_no_traceback_and_the_details_go_to_the_log(self):
        with self.assertLogs("finanzanalyse.ui", logging.ERROR) as logs:
            status, headers, body = self.request("/api/kaputt")
        self.assertEqual(status, 500)
        self.assertEqual(self.header(headers, "Content-Type"), "application/json; charset=utf-8")
        self.assertNotIn(b"Traceback", body)
        self.assertNotIn(b"geheimer", body)
        self.assertIn(b'"fehler"', body)
        self.assertIn("geheimer Pfad", "\n".join(logs.output))

    def test_unknown_query_parameter_is_400_json(self):
        status, _, body = self.request("/api/app?q=x")
        self.assertEqual(status, 400)
        self.assertIn(b'"fehler"', body)

    def test_token_never_reaches_the_log(self):
        with self.assertLogs("finanzanalyse", logging.DEBUG) as logs:
            self.request("/api/app")
            self.request("/gibtesnicht")
            self.request("/api/app", method="POST")
            self.request("/api/kaputt")
            self.request(f"/original/{self.sha}")
            self.request("/api/app", token=False, headers={"X-Archiv-Token": TOKEN})
            self.request(f"/api/app%3Ft={TOKEN}", token=False)
            self.raw(f"GET /api/app?t={TOKEN} HTTP/9.9\r\n\r\n".encode())
            self.raw(f"GET /api/app?t={TOKEN}\r\n\r\n".encode())
        text = "\n".join(logs.output)
        self.assertIn("/api/app", text)
        self.assertNotIn(TOKEN, text)
        self.assertNotIn(TOKEN[:12], text)

    def raw(self, request: bytes):
        """send raw bytes, parse the answer minimally: (status, headers, body)"""
        with socket.create_connection(("127.0.0.1", self.server.port), timeout=10) as s:
            s.sendall(request)
            data = b""
            while chunk := s.recv(65536):
                data += chunk
        head, _, body = data.partition(b"\r\n\r\n")
        lines = head.decode("iso-8859-1").split("\r\n")
        status = int(lines[0].split()[1])
        headers = [tuple(part.strip() for part in line.split(":", 1)) for line in lines[1:] if ":" in line]
        return status, headers, body


if __name__ == "__main__":
    unittest.main()
