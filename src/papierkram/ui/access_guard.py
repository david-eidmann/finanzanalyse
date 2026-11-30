"""The gate in front of every route (design section 3), pure - no I/O: the Host header must be exactly
'127.0.0.1:<port>' (DNS rebinding), the request must carry the token of this start (query 't' or header
X-Archiv-Token; every value given must match, compared in constant time), and the method must be one the
router serves (today only GET; anything else 405 with Allow). Host and token come first: without them
nobody learns anything, not even which methods exist."""
from __future__ import annotations

import hmac

from .response import Response


class AccessGuard:
    TOKEN_PARAM = "t"
    TOKEN_HEADER = "X-Archiv-Token"
    FORBIDDEN = "Kein Zugriff - diese Seite gehört zu einer anderen oder beendeten Sitzung."
    NOT_ALLOWED = "Diese Methode gibt es hier nicht."

    def __init__(self, token: str, host: str, port: int, methods: frozenset[str]):
        if not token:
            raise ValueError("empty token")
        self._token = token.encode("utf-8")
        self.expected_host = f"{host}:{port}"
        self.methods = frozenset(methods)

    def check(self, method: str, hosts: list[str], tokens: list[str]) -> Response | None:
        """None when the request may pass; else the refusal to send. hosts: every Host header,
        tokens: every token value of the query and the header"""
        if len(hosts) != 1 or hosts[0] != self.expected_host:
            return Response.text(403, self.FORBIDDEN)
        if not tokens or not all(self._matches(t) for t in tokens):
            return Response.text(403, self.FORBIDDEN)
        if method not in self.methods:
            return Response.text(405, self.NOT_ALLOWED, (("Allow", ", ".join(sorted(self.methods))),))
        return None

    def _matches(self, candidate: str) -> bool:
        return hmac.compare_digest(candidate.encode("utf-8", "replace"), self._token)
