"""PowerPoint presentations (pptx, ppsx): the text of every slide, in presentation order.

Rules: slide order from ppt/presentation.xml (sldIdLst) and its relationships; per slide the marker
PartMarkers.slide(n), then the text of the shapes in document order (groups followed; paragraphs
with line breaks; slide-number placeholders left out), tables as Markdown tables, and the speaker notes
under 'Notizen:'. A slide without text is '[kein Text auf dieser Folie]'. A presentation without any text
(only pictures) is unreadable. parts = number of slides."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from ..transcription.errors import UnreadableDocumentError
from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .local_text_reader import LocalTextReader
from .markdown_table import MarkdownTable
from .opc_relationships import OpcRelationships
from .part_markers import PartMarkers
from .safe_xml import SafeXml
from .zip_parts import ZipParts


class PptxReader(LocalTextReader):
    PRESENTATION = "ppt/presentation.xml"
    GROUPS = {"spTree", "grpSp", "AlternateContent", "Choice"}
    NO_TEXT_PLACEHOLDERS = {"sldNum", "sldImg"}

    def read(self, path: Path) -> ExtractedText:
        builder = ExtractedTextBuilder(path.name)
        with ZipParts(path) as parts:
            if not parts.has(self.PRESENTATION):
                raise UnreadableDocumentError(f"{path.name}: keine Präsentation ({self.PRESENTATION} fehlt)")
            relations = OpcRelationships.of(parts, self.PRESENTATION)
            slides = [relations.get(SafeXml.relation_id(i), ("", ""))[1]
                      for lst in SafeXml.children(parts.xml(self.PRESENTATION), "sldIdLst")
                      for i in SafeXml.children(lst, "sldId")]
            filled = 0
            for number, part in enumerate(slides, start=1):
                if not part or not parts.has(part):
                    raise UnreadableDocumentError(f"{path.name}: Folie {number} fehlt im Container")
                builder.text(PartMarkers.slide(number))
                blocks = self._blocks(parts.xml(part), builder)
                notes = self._notes(parts, part)
                if blocks:
                    builder.text("\n\n".join(blocks))
                if notes:
                    builder.text("Notizen:\n" + notes)
                if blocks or notes:
                    filled += 1
                else:
                    builder.text("[kein Text auf dieser Folie]")
        if not filled:
            raise UnreadableDocumentError(
                f"{path.name}: enthält keinen lesbaren Text (nur Bilder?) - als PDF speichern und neu einwerfen")
        return builder.build(parts=len(slides))

    def _blocks(self, root: ET.Element, builder: ExtractedTextBuilder) -> list[str]:
        tree = next(SafeXml.descendants(root, "spTree"), None)
        blocks: list[str] = []
        if tree is not None:
            self._walk(tree, blocks, builder)
        return blocks

    def _walk(self, parent: ET.Element, blocks: list[str], builder: ExtractedTextBuilder) -> None:
        for child in parent:
            name = SafeXml.local(child.tag)
            if name in self.GROUPS:
                self._walk(child, blocks, builder)
            elif name == "sp":
                if self._placeholder(child) not in self.NO_TEXT_PLACEHOLDERS:
                    text = self._paragraphs(child)
                    if text:
                        blocks.append(text)
            elif name == "graphicFrame":
                for table in SafeXml.descendants(child, "tbl"):
                    rows = [[self._paragraphs(cell) for cell in SafeXml.children(row, "tc")]
                            for row in SafeXml.children(table, "tr")]
                    builder.head(rows)
                    rendered = MarkdownTable.render(rows, builder.name)
                    if rendered:
                        blocks.append(rendered)

    def _placeholder(self, shape: ET.Element) -> str:
        for ph in SafeXml.descendants(shape, "ph"):
            return SafeXml.attr(ph, "type", "") or ""
        return ""

    def _paragraphs(self, container: ET.Element) -> str:
        lines = []
        for paragraph in SafeXml.descendants(container, "p"):
            pieces = []
            for item in paragraph.iter():
                name = SafeXml.local(item.tag)
                if name == "t":
                    pieces.append(item.text or "")
                elif name == "br":
                    pieces.append("\n")
            line = "".join(pieces).strip()
            if line:
                lines.append(line)
        return "\n".join(lines)

    def _notes(self, parts: ZipParts, slide_part: str) -> str:
        for kind, target in OpcRelationships.of(parts, slide_part).values():
            if kind == "notesSlide" and parts.has(target):
                texts = []
                for shape in SafeXml.descendants(parts.xml(target), "sp"):
                    if self._placeholder(shape) not in self.NO_TEXT_PLACEHOLDERS | {"sldImg", "hdr", "dt", "ftr"}:
                        text = self._paragraphs(shape)
                        if text:
                            texts.append(text)
                return "\n".join(texts)
        return ""
