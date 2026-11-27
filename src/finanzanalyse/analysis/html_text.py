"""Escaping and tiny element builder for the HTML report. Plain str is escaped, RawHtml passes."""
from __future__ import annotations

import html

from .raw_html import RawHtml


class HtmlText:
    @staticmethod
    def esc(value) -> str:
        if isinstance(value, RawHtml):
            return str(value)
        return html.escape(str(value), quote=True)

    @classmethod
    def el(cls, tag: str, content="", css: str | None = None, **attrs) -> RawHtml:
        """<tag class=css attrs>content</tag>; content is escaped unless RawHtml, attr values always."""
        attr_text = f' class="{html.escape(css, quote=True)}"' if css else ""
        for key, val in attrs.items():
            attr_text += f' {key.rstrip("_").replace("_", "-")}="{html.escape(str(val), quote=True)}"'
        return RawHtml(f"<{tag}{attr_text}>{cls.esc(content)}</{tag}>")

    @classmethod
    def join(cls, parts) -> RawHtml:
        return RawHtml("".join(cls.esc(p) for p in parts))
