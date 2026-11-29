"""Route, Router, UiRequest, UiSite, Response and SecurityHeaders without a server."""
import datetime as dt
import unittest

from finanzanalyse.ui.json_response import JsonResponse
from finanzanalyse.ui.request_error import RequestError
from finanzanalyse.ui.response import Response
from finanzanalyse.ui.route import Route
from finanzanalyse.ui.router import Router
from finanzanalyse.ui.security_headers import SecurityHeaders
from finanzanalyse.ui.ui_request import UiRequest

SHA = "ab" * 32


class DocRoute(Route):
    pattern = "/api/dokument/" + Route.ID

    def handle(self, request):
        return JsonResponse.of({"id": request.params["id"]})


class SaveRoute(DocRoute):
    method = "POST"


class RouterTest(unittest.TestCase):
    def test_exact_match_with_id(self):
        router = Router([DocRoute()])
        route, params = router.find("GET", f"/api/dokument/{SHA}")
        self.assertEqual(params, {"id": SHA})
        for path in (f"/api/dokument/{SHA}/", f"/api/dokument/{SHA[:-1]}", f"/api/dokument/{SHA.upper()}",
                     f"/api/dokument/{SHA}x", f"x/api/dokument/{SHA}", f"/api/dokument/{SHA}\n"):
            self.assertIsNone(router.find("GET", path), path)

    def test_methods_and_a_later_post_route(self):
        router = Router([DocRoute()])
        self.assertEqual(router.methods(), frozenset({"GET"}))
        self.assertIsNone(router.find("POST", f"/api/dokument/{SHA}"))
        router.add(SaveRoute())
        self.assertEqual(router.methods(), frozenset({"GET", "POST"}))
        self.assertIsInstance(router.find("POST", f"/api/dokument/{SHA}")[0], SaveRoute)

    def test_same_route_twice_is_a_bug(self):
        with self.assertRaises(ValueError):
            Router([DocRoute(), DocRoute()])

    def test_pattern_must_be_a_path(self):
        class Bad(Route):
            pattern = "api"
        with self.assertRaises(ValueError):
            Bad()


class UiRequestTest(unittest.TestCase):
    def request(self, **query):
        return UiRequest("GET", "/x", {}, {k: v if isinstance(v, list) else [v] for k, v in query.items()})

    def test_values(self):
        r = self.request(a="1", b=["x", "y"], d="2026-11-29", n="25")
        self.assertEqual(r.one("a"), "1")
        self.assertEqual(r.one("fehlt", "z"), "z")
        self.assertEqual(r.all("b"), ["x", "y"])
        self.assertTrue(r.flag("a"))
        self.assertFalse(r.flag("fehlt"))
        self.assertEqual(r.day("d"), dt.date(2026, 11, 29))
        self.assertEqual(r.number("n", 10, 10, 100), 25)
        self.assertEqual(r.number("fehlt", 10, 10, 100), 10)

    def test_bad_values_are_400(self):
        r = self.request(b=["x", "y"], f="ja", d="29.11.2026", d2="2026-02-30", n="5", m="-1", u="²")
        for call in (lambda: r.one("b"), lambda: r.flag("f"), lambda: r.day("d"), lambda: r.day("d2"),
                     lambda: r.number("n", 10, 10, 100), lambda: r.number("m", 10, 0, 100),
                     lambda: r.number("u", 1, 0, 100)):
            with self.assertRaises(RequestError) as caught:
                call()
            self.assertEqual(caught.exception.status, 400)


class ResponseTest(unittest.TestCase):
    def test_json_error_shape(self):
        response = JsonResponse.error(404, "Gibt es nicht <b>")
        self.assertEqual(response.body.decode("utf-8"), '{"fehler":"Gibt es nicht <b>"}')
        self.assertEqual(response.content_type, "application/json; charset=utf-8")

    def test_page_needs_a_nonce_and_others_none(self):
        with self.assertRaises(ValueError):
            Response(200, b"", "text/html", "page")
        with self.assertRaises(ValueError):
            Response(200, b"", "text/plain", "text", nonce="x" * 16)
        with self.assertRaises(ValueError):
            Response(200, b"", "text/plain", "anders")

    def test_security_headers_by_kind(self):
        page = dict(SecurityHeaders.for_response(Response(200, b"", "text/html", "page", nonce="N" * 16)))
        self.assertIn("script-src 'nonce-NNNNNNNNNNNNNNNN'", page["Content-Security-Policy"])
        original = dict(SecurityHeaders.for_response(Response(200, b"", "application/pdf", "original")))
        self.assertEqual(original["Content-Security-Policy"], "default-src 'none'; frame-ancestors 'self'")
        for headers in (page, original):
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertFalse(any(name.lower().startswith("access-control") for name in headers))


if __name__ == "__main__":
    unittest.main()
