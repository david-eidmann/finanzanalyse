"""The headers every response carries (design section 3): no caching, no sniffing, no referrer, same-origin
resource and opener policy, and a Content-Security-Policy by kind - the page allows only its own nonced
script and style and same-origin fetches, frames and images; JSON and plain text allow nothing; an original
may be framed by the page only. Never a CORS header."""
from __future__ import annotations

from .response import Response


class SecurityHeaders:
    COMMON = (
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"),
        ("Referrer-Policy", "no-referrer"),
        ("Cross-Origin-Resource-Policy", "same-origin"),
        ("Cross-Origin-Opener-Policy", "same-origin"),
    )
    PAGE_CSP = ("default-src 'none'; script-src 'nonce-{n}'; style-src 'nonce-{n}'; img-src 'self'; "
                "frame-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    # Originals (PDF, images, text) all keep the strict policy. Measured 2026-11-29 with headless Edge driven over
    # DevTools in real time (a real one-page PDF, screenshot 4 s after load): with 'default-src 'none';
    # frame-ancestors 'self'' Edge's viewer renders the PDF inside the page's iframe and as a tab, exactly like
    # without any CSP and like the relaxed candidates (object-src 'self'; + script/style-src; frame-ancestors
    # alone). Only Edge's '--screenshot' mode (virtual time budget) shows the strict variant blank while the
    # no-CSP one paints - a difference of that capture mode, not of a real session; no reason to relax.
    CSP = {
        "json": "default-src 'none'; frame-ancestors 'none'",
        "text": "default-src 'none'; frame-ancestors 'none'",
        "original": "default-src 'none'; frame-ancestors 'self'",
    }

    @classmethod
    def for_response(cls, response: Response) -> list[tuple[str, str]]:
        if response.kind == "page":
            csp = cls.PAGE_CSP.format(n=response.nonce)
        else:
            csp = cls.CSP[response.kind]
        return [*cls.COMMON, ("Content-Security-Policy", csp)]
