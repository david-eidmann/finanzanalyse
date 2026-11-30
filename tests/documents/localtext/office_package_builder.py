"""Builds tiny office packages (zip files with invented content) for the reader tests."""
from __future__ import annotations

import zipfile
from pathlib import Path

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
ODF = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
       'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
       'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
       'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0"')


class OfficePackageBuilder:
    @staticmethod
    def zip(path: Path, members: dict[str, str | bytes]) -> Path:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for name, content in members.items():
                z.writestr(name, content)
        return path

    @classmethod
    def docx(cls, path: Path, body: str, extra: dict[str, str] | None = None) -> Path:
        return cls.zip(path, {"word/document.xml": f"<w:document {W}><w:body>{body}</w:body></w:document>",
                              **(extra or {})})

    @classmethod
    def xlsx(cls, path: Path, sheets: list[tuple[str, str]], shared: list[str], styles: str, date1904=False) -> Path:
        members = {
            "xl/workbook.xml": f"<workbook {S} {R}><workbookPr date1904=\"{int(date1904)}\"/><sheets>"
            + "".join(f'<sheet name="{n}" sheetId="{i}" r:id="rId{i}"/>' for i, (n, _) in enumerate(sheets, 1))
            + "</sheets></workbook>",
            "xl/_rels/workbook.xml.rels": "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
            + "".join(f'<Relationship Id="rId{i}" Type="{REL}/worksheet" Target="worksheets/sheet{i}.xml"/>'
                      for i in range(1, len(sheets) + 1)) + "</Relationships>",
            "xl/sharedStrings.xml": f"<sst {S}>" + "".join(f"<si><t>{s}</t></si>" for s in shared) + "</sst>",
            "xl/styles.xml": styles,
        }
        for i, (_, data) in enumerate(sheets, 1):
            members[f"xl/worksheets/sheet{i}.xml"] = f"<worksheet {S}><sheetData>{data}</sheetData></worksheet>"
        return cls.zip(path, members)

    @classmethod
    def pptx(cls, path: Path, slides: list[tuple[str, str]]) -> Path:
        """slides: (shape xml, notes text or '')"""
        members = {
            "ppt/presentation.xml": f"<p:presentation {P} {R}><p:sldIdLst>"
            + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i}"/>' for i in range(1, len(slides) + 1))
            + "</p:sldIdLst></p:presentation>",
            "ppt/_rels/presentation.xml.rels": "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
            + "".join(f'<Relationship Id="rId{i}" Type="{REL}/slide" Target="slides/slide{i}.xml"/>'
                      for i in range(1, len(slides) + 1)) + "</Relationships>",
        }
        for i, (shapes, notes) in enumerate(slides, 1):
            members[f"ppt/slides/slide{i}.xml"] = (
                f"<p:sld {P} {A}><p:cSld><p:spTree>{shapes}</p:spTree></p:cSld></p:sld>")
            if notes:
                members[f"ppt/slides/_rels/slide{i}.xml.rels"] = (
                    "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
                    f'<Relationship Id="rId1" Type="{REL}/notesSlide" Target="../notesSlides/notesSlide{i}.xml"/>'
                    "</Relationships>")
                members[f"ppt/notesSlides/notesSlide{i}.xml"] = (
                    f"<p:notes {P} {A}><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{notes}</a:t></a:r></a:p>"
                    "</p:txBody></p:sp></p:spTree></p:cSld></p:notes>")
        return cls.zip(path, members)

    @classmethod
    def odf(cls, path: Path, body: str) -> Path:
        return cls.zip(path, {"content.xml": f"<office:document-content {ODF}><office:body>{body}</office:body>"
                                             "</office:document-content>"})
