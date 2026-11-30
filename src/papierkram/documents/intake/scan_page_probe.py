"""What each page of a PDF is made of, for the mixed bank folder rule (BankStatementGuard, rule 4):
- scan: raster images cover at least MIN_COVERAGE of the page box (their drawn areas clipped to the
  page, added up, at most 1) - a scanned or photographed paper; what the text layer of such a page
  holds (an OCR line, a scan-app footer) says nothing about what the image shows;
- blank: no characters, no image, no line, rectangle or curve - a truly empty page.
A page with neither is born-digital: its text layer is all it shows (logos and lines aside).
Any error while reading propagates (the caller refuses the file: fail closed)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ScanPageProbe:
    MIN_COVERAGE = 0.5          # share of the page area covered by raster images: a scan

    scan: bool
    blank: bool

    @classmethod
    def pages(cls, path: Path) -> list["ScanPageProbe"]:
        import pdfplumber  # heavy, loaded only when a short page has to be looked at

        with pdfplumber.open(Path(path)) as pdf:
            return [cls._of(page) for page in pdf.pages]

    @classmethod
    def _of(cls, page) -> "ScanPageProbe":
        x0, top, x1, bottom = page.bbox
        area = (x1 - x0) * (bottom - top)
        covered = 0.0
        for image in page.images:
            width = min(float(image["x1"]), x1) - max(float(image["x0"]), x0)
            height = min(float(image["bottom"]), bottom) - max(float(image["top"]), top)
            if width > 0 and height > 0:
                covered += width * height
        coverage = min(1.0, covered / area) if area > 0 else 0.0
        blank = not (page.chars or page.images or page.lines or page.rects or page.curves)
        return cls(scan=coverage >= cls.MIN_COVERAGE, blank=blank)
