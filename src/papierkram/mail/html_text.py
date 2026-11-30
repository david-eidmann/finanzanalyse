"""Plain text from an HTML mail body (stdlib html.parser): drops script/style/head, keeps line
structure at block elements, collapses whitespace."""
from __future__ import annotations

import html.parser
import re


class HtmlText(html.parser.HTMLParser):
    SKIP = {"script", "style", "head", "title"}
    BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "td", "th"}
    SPACES = re.compile(r"[ \t\r\f\v ]+")
    LINES = re.compile(r"\n\s*\n+")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip = 0

    @classmethod
    def convert(cls, markup: str) -> str:
        parser = cls()
        try:
            parser.feed(markup)
            parser.close()
        except (AssertionError, ValueError):  # badly broken markup: keep what was read
            pass
        return parser.text()

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCK:
            self._parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        elif tag in self.BLOCK:
            self._parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self._parts.append(data)

    def text(self) -> str:
        joined = self.SPACES.sub(" ", "".join(self._parts))
        joined = "\n".join(line.strip() for line in joined.split("\n"))
        return self.LINES.sub("\n\n", joined).strip()
