"""What two files with the same text fingerprint must also share before the intake stores the second one
as a version of the first without an API call (the text-identical shortcut, review M6). The text layer
alone does not prove the same paper: a blank form and the same form filled in through form fields, a
letter and the same letter with image-only attachment pages, two scans whose only text is a
scanner-app footer all have equal fingerprints.

The shortcut applies only when both shapes are complete and equal:
- the same page count;
- every page of both files has a text layer (pages_without_text 0 - an image page may show anything);
- the text layer of both is substantial: on average at least MIN_WORDS_PER_PAGE words per page. Two
  different scans that share only a small text layer (the footer a scan app prints on every page)
  have a text layer on every page and the same fingerprint - but that text says nothing about the
  paper;
- the same annotations (form field values, notes, stamps: page, subtype, name, value, contents) -
  what a viewer adds on top of the page content is not in the text layer.
A PDF whose annotations cannot be read gives an incomplete shape (fail closed: the normal way, API)."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from ..transcription.document_media_type import DocumentMediaType
from ..transcription.local_text_extractor import LocalTextExtractor
from ..transcription.page_markers import PageMarkers
from .file_inspection import FileInspection

log = logging.getLogger("finanzanalyse.documents.intake")


@dataclass(frozen=True)
class PaperShape:
    MIN_WORDS_PER_PAGE = 40         # below this average the text layer does not prove the same paper

    pages: int | None
    pages_without_text: int
    annotations: tuple[tuple[str, ...], ...] | None     # None: not readable
    words: int = field(default=0, compare=False)        # words of the text layer (whitespace-separated)

    @classmethod
    def of(cls, path: Path, inspection: FileInspection) -> "PaperShape":
        annotations: tuple[tuple[str, ...], ...] | None = ()
        if inspection.media_type == DocumentMediaType.PDF:
            annotations = cls._annotations(Path(path))
        return cls(inspection.pages, inspection.pages_without_text, annotations, cls._words(inspection.local_text))

    @staticmethod
    def _words(local_text: str | None) -> int:
        """the words of the text layer - page markers and the empty-page filler not counted"""
        text = PageMarkers.PATTERN.sub(" ", local_text or "").replace(LocalTextExtractor.EMPTY_PAGE, " ")
        return len(text.split())

    @property
    def words_per_page(self) -> float:
        return self.words / max(self.pages or 1, 1)

    @property
    def substantial(self) -> bool:
        return self.words_per_page >= self.MIN_WORDS_PER_PAGE

    @property
    def complete(self) -> bool:
        return self.pages_without_text == 0 and self.annotations is not None and self.substantial

    def same_paper_as(self, other: "PaperShape") -> bool:
        return self.complete and other.complete and self == other

    @classmethod
    def _annotations(cls, path: Path) -> tuple[tuple[str, ...], ...] | None:
        import pdfplumber  # heavy, loaded only when a PDF is compared
        from pdfminer.pdftypes import resolve1

        try:
            with pdfplumber.open(path) as pdf:
                found = []
                for page in pdf.pages:
                    for annot in page.annots:
                        data = annot.get("data") or {}
                        value = resolve1(data.get("V"))
                        parent = resolve1(data.get("Parent"))
                        if value is None and isinstance(parent, dict):
                            value = resolve1(parent.get("V"))
                        found.append((str(annot.get("page_number")), cls._text(resolve1(data.get("Subtype"))),
                                      cls._text(annot.get("title")), cls._text(value),
                                      cls._text(annot.get("contents"))))
                return tuple(sorted(found))
        except Exception as e:      # noqa: BLE001 - a damaged PDF raises nearly anything: no shortcut then
            log.info("%s: annotations not readable (%s) - no text-identical shortcut", path.name, type(e).__name__)
            return None

    @staticmethod
    def _text(value) -> str:
        if value is None:
            return ""
        if isinstance(value, bytes):
            return value.decode("latin-1")
        return str(value)
