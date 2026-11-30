"""The relationships of an OOXML part (xlsx workbook -> sheets, pptx presentation -> slides, slide ->
notes): id -> (type, target part path in the package). The type is the last segment of the type URL
('worksheet', 'slide', 'notesSlide'); external targets are left out."""
from __future__ import annotations

import posixpath

from .safe_xml import SafeXml
from .zip_parts import ZipParts


class OpcRelationships:
    @classmethod
    def of(cls, parts: ZipParts, source_part: str) -> dict[str, tuple[str, str]]:
        directory, base = posixpath.split(source_part)
        rels_name = posixpath.join(directory, "_rels", base + ".rels")
        if not parts.has(rels_name):
            return {}
        result = {}
        for rel in parts.xml(rels_name):
            if SafeXml.local(rel.tag) != "Relationship" or rel.get("TargetMode") == "External":
                continue
            target = rel.get("Target", "")
            path = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(directory, target))
            result[rel.get("Id", "")] = (rel.get("Type", "").rsplit("/", 1)[-1], path)
        return result
