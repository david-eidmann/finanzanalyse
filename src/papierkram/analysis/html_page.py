"""The frame of every standalone HTML page of the analysis: German document, inline stylesheet (the report
styles plus page-specific rules), header with title and date line, section navigation, main part and an
optional inline script. No external resource: the file opens offline."""
from __future__ import annotations

from typing import Sequence

from .german_format import GermanFormat as G
from .html_text import HtmlText as H
from .raw_html import RawHtml
from .report_styles import ReportStyles


class HtmlPage:
    def __init__(self, extra_css: str = "", script: str = ""):
        self.extra_css, self.script = extra_css, script

    def render(self, data: dict, header_lines: Sequence[RawHtml | str], nav: Sequence[tuple[str, str]],
               main: RawHtml) -> str:
        """data: title, today, generated_at; nav: (anchor id, label)"""
        title = data["title"]
        header = H.el("header", H.join([
            H.el("h1", title),
            H.el("p", f"Stand {G.date(data['today'])} (erstellt {G.timestamp(data['generated_at'])})", "stand"),
            *(H.el("p", line, "summary") for line in header_lines)]), "top")
        menu = H.el("nav", H.el("ul", H.join(H.el("li", H.el("a", label, href=f"#{anchor}")) for anchor, label in nav)))
        script = f"<script>{self.script}</script>" if self.script else ""
        return ("<!DOCTYPE html>\n"
                '<html lang="de"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1">'
                f"<title>{H.esc(title)}</title><style>{ReportStyles.CSS}{self.extra_css}</style></head>"
                f"<body>{header}{menu}{H.el('main', main)}{script}</body></html>\n")
