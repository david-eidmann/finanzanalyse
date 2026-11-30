"""XML files (e-invoices, exports, forms): an outline of the elements.

Rules: SafeXml parses (entity definitions refused). First line 'XML-Dokument, Wurzel: <name> (<namespace>)',
then one line per element, two spaces per depth: 'Name: text' for an element with text, 'Name' alone
for a container, attributes (not xmlns, not schemaLocation) appended as ' [name=value, ...]'. Text of
more than 2 000 characters without spaces that looks like base64 (an embedded PDF in an e-invoice) is
replaced by '[eingebettete Daten, N Zeichen]'."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .local_text_reader import LocalTextReader
from .safe_xml import SafeXml


class XmlReader(LocalTextReader):
    PAYLOAD_CHARS = 2000
    BASE64 = re.compile(r"[A-Za-z0-9+/=_-]+")

    def read(self, path: Path) -> ExtractedText:
        root = SafeXml.parse(path.read_bytes(), path.name)
        namespace = SafeXml.namespace(root.tag) or "ohne Namespace"
        lines = [f"XML-Dokument, Wurzel: {SafeXml.local(root.tag)} ({namespace})"]
        stack = [(root, 0)]
        while stack:
            element, depth = stack.pop()
            lines.append("  " * depth + self._line(element))
            stack.extend((child, depth + 1) for child in reversed(list(element)) if isinstance(child.tag, str))
        builder = ExtractedTextBuilder(path.name)
        builder.text("\n".join(lines))
        return builder.build()

    def _line(self, element: ET.Element) -> str:
        parts = [(element.text or "")] + [(child.tail or "") for child in element]
        text = " ".join(self._shown(p) for p in parts if p.strip())
        line = SafeXml.local(element.tag) + (f": {text}" if text else "")
        attributes = [f"{SafeXml.local(k)}={self._shown(v)}" for k, v in element.attrib.items()
                      if SafeXml.local(k) != "schemaLocation" and not k.startswith("xmlns")]
        return line + (f" [{', '.join(attributes)}]" if attributes else "")

    def _shown(self, text: str) -> str:
        text = text.strip()
        compact = re.sub(r"\s+", "", text)
        if len(compact) > self.PAYLOAD_CHARS and " " not in text and self.BASE64.fullmatch(compact):
            return f"[eingebettete Daten, {len(compact)} Zeichen]"
        return " ".join(text.split())
