"""How the server listens: always 127.0.0.1, the port (0 = any free one) and the token of this start
(secrets.token_urlsafe(32) unless a test sets its own)."""
from __future__ import annotations

import secrets
from dataclasses import dataclass, field

from .ui_error import UiError


@dataclass(frozen=True)
class ServerSettings:
    HOST = "127.0.0.1"

    port: int = 0
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)

    def __post_init__(self):
        if not 0 <= self.port <= 65535:
            raise UiError(f"Port {self.port} gibt es nicht (0 bis 65535, 0 = ein freier).")
        if len(self.token) < 16:
            raise ValueError("token too short")

    def url(self, port: int) -> str:
        """the address to open; it contains the token - say it on the console only, never log it"""
        return f"http://{self.HOST}:{port}/?{self.token_query()}"

    def token_query(self) -> str:
        return f"t={self.token}"
