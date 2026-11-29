"""The one page (page.html, shipped as package data): read once at the start, and for every response the
fresh CSP nonce put into its one <script nonce> and its one <style nonce> tag (an existing nonce="..." value
is replaced). A page without exactly one of each cannot satisfy the CSP and is refused at the start."""
from __future__ import annotations

import re
from importlib import resources

from .ui_error import UiError


class Page:
    FILE_NAME = "page.html"
    TAG = re.compile(r'<(script|style)\s+nonce(?:="[^"<>]*")?\s*>')
    NONCE = re.compile(r"^[A-Za-z0-9_-]{16,}$")

    def __init__(self, html: str):
        tags = [m.group(1) for m in self.TAG.finditer(html)]
        if sorted(tags) != ["script", "style"]:
            raise UiError(f"Die Seite {self.FILE_NAME} braucht genau ein <script nonce> und ein <style nonce> "
                          f"(gefunden: {', '.join(tags) or 'keins'}).")
        self.html = html

    @classmethod
    def load(cls) -> "Page":
        try:
            text = resources.files("finanzanalyse.ui").joinpath(cls.FILE_NAME).read_text(encoding="utf-8")
        except FileNotFoundError:
            raise UiError(f"Die Seite {cls.FILE_NAME} fehlt im Paket finanzanalyse.ui - Installation "
                          "unvollständig?") from None
        return cls(text)

    def render(self, nonce: str) -> bytes:
        if not self.NONCE.match(nonce):
            raise ValueError("nonce must be URL-safe base64 of at least 16 characters")
        return self.TAG.sub(lambda m: f'<{m.group(1)} nonce="{nonce}">', self.html).encode("utf-8")
