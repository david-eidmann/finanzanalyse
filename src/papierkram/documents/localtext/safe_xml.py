"""XML of untrusted files, parsed safely, plus the small helpers the readers share.

Rules: data that declares an entity ('<!ENTITY', also in UTF-16) is refused (entity expansion, billion
laughs); a parse error or a nesting deeper than MAX_DEPTH is an UnreadableDocumentError. Namespaces
are ignored by the helpers: local() strips '{ns}', attr() finds an attribute by its local name (so
'r:id' of any relationships namespace, strict or transitional OOXML, is found as 'id')."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Iterator

from ..transcription.errors import UnreadableDocumentError


class SafeXml:
    MAX_DEPTH = 100

    @classmethod
    def parse(cls, data: bytes, name: str) -> ET.Element:
        if b"<!ENTITY" in data or b"<!ENTITY" in data.replace(b"\x00", b""):
            raise UnreadableDocumentError(f"{name}: XML mit Entitätsdefinitionen wird nicht gelesen (unsicher)")
        try:
            root = ET.fromstring(data)
        except ET.ParseError as e:
            raise UnreadableDocumentError(f"{name}: kein gültiges XML ({e})") from None
        stack = [(root, 1)]
        while stack:
            element, depth = stack.pop()
            if depth > cls.MAX_DEPTH:
                raise UnreadableDocumentError(f"{name}: XML zu tief verschachtelt (über {cls.MAX_DEPTH} Ebenen)")
            stack.extend((child, depth + 1) for child in element)
        return root

    @staticmethod
    def local(tag) -> str:
        return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""

    @staticmethod
    def namespace(tag) -> str:
        return tag[1:].split("}", 1)[0] if isinstance(tag, str) and tag.startswith("{") else ""

    @classmethod
    def attr(cls, element: ET.Element, name: str, default: str | None = None) -> str | None:
        for key, value in element.attrib.items():
            if cls.local(key) == name:
                return value
        return default

    @classmethod
    def relation_id(cls, element: ET.Element) -> str:
        """the 'r:id' of an element (the namespaced 'id' attribute, not a plain id like sldId's number)"""
        for key, value in element.attrib.items():
            if key.startswith("{") and cls.local(key) == "id":
                return value
        return ""

    @classmethod
    def children(cls, element: ET.Element, *names: str) -> Iterator[ET.Element]:
        for child in element:
            if cls.local(child.tag) in names:
                yield child

    @classmethod
    def child(cls, element: ET.Element, name: str) -> ET.Element | None:
        return next(cls.children(element, name), None)

    @classmethod
    def descendants(cls, element: ET.Element, *names: str) -> Iterator[ET.Element]:
        for item in element.iter():
            if item is not element and cls.local(item.tag) in names:
                yield item
