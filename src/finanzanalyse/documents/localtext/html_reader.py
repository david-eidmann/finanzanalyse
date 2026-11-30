"""HTML pages (html, htm): the visible text, nothing loaded from outside (html.parser; no URL is opened).

Rules: decoding - a byte order mark, else a charset named by <meta> in the first 4096 bytes, else
TextDecoding; the text itself is made by HtmlTextParser (title first as '# ' heading, scripts, styles and
hidden parts skipped, data tables as Markdown tables). A page with fewer than LocalTextLimits.MIN_HTML_CHARS
visible non-space characters is decoration (mail logos, tracking pages) and gives NotPaperworkError - left
out on purpose, not a failure. table_heads = the data tables."""
from __future__ import annotations

import codecs
import re
from pathlib import Path

from ..transcription.errors import NotPaperworkError
from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .html_text_parser import HtmlTextParser
from .local_text_limits import LocalTextLimits
from .local_text_reader import LocalTextReader
from .text_decoding import TextDecoding


class HtmlReader(LocalTextReader):
    CHARSET = re.compile(rb"charset\s*=\s*[\"']?\s*([A-Za-z0-9_.:-]+)", re.IGNORECASE)
    SNIFF_BYTES = 4096
    BOMS = (codecs.BOM_UTF8, codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)

    def read(self, path: Path) -> ExtractedText:
        parser = HtmlTextParser()
        data = path.read_bytes()
        TextDecoding.require_text(data, path.name)
        parser.feed(self._decode(data))
        lines = parser.lines()
        if parser.visible < LocalTextLimits.MIN_HTML_CHARS:
            raise NotPaperworkError(f"{path.name}: HTML-Seite ohne nennenswerten Text ({parser.visible} Zeichen) - "
                                    f"Mail-Dekoration, bewusst ausgelassen")
        builder = ExtractedTextBuilder(path.name)
        title = " ".join(parser.title.split())
        builder.text((f"# {title}\n\n" if title else "") + "\n".join(lines))
        for table in parser.tables:
            builder.head(table)
        return builder.build()

    def _decode(self, data: bytes) -> str:
        if data.startswith(self.BOMS):
            return TextDecoding.decode(data)
        match = self.CHARSET.search(data[:self.SNIFF_BYTES])
        if match:
            try:
                return data.decode(codecs.lookup(match.group(1).decode("ascii")).name, errors="replace") \
                    .replace("\r\n", "\n").replace("\r", "\n")
            except LookupError:
                pass
        return TextDecoding.decode(data)
