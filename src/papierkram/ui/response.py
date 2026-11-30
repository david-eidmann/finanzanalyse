"""What a route answers: status, body bytes, content type and the kind that decides the security
headers (SecurityHeaders): 'page' (needs the nonce of its CSP), 'json', 'original', 'text' (plain-text
refusals of the guard). Extra headers (Content-Disposition, Allow) come as pairs."""
from __future__ import annotations

from dataclasses import dataclass

KINDS = ("page", "json", "original", "text")


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes
    content_type: str
    kind: str
    headers: tuple[tuple[str, str], ...] = ()
    nonce: str | None = None

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"response kind {self.kind!r}")
        if (self.kind == "page") != (self.nonce is not None):
            raise ValueError("a page response needs a nonce, every other kind none")

    @classmethod
    def text(cls, status: int, text: str, headers: tuple[tuple[str, str], ...] = ()) -> "Response":
        """a short plain-text answer (guard refusals, low-level protocol errors)"""
        return cls(status, text.encode("utf-8"), "text/plain; charset=utf-8", "text", headers)
