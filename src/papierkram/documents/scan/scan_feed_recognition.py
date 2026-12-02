"""Which files are raw scanner feeds (asked by 'scan lauf' and by 'papierkram eingang', which must never send a
raw feed to the intake as one document): a PDF whose name matches [scan] muster (ScanSettings) and whose every
page is exactly one raster image and nothing else (no text layer, no vector drawing) filling the page - the
image's aspect ratio is the page's (a photo pasted into a letter is not a feed). A PDF that cannot be opened
is no feed (it goes the way of every other file)."""
from __future__ import annotations

import logging
from pathlib import Path

from ..documents_error import DocumentsError
from .local.scan_pdf import ScanPdf
from .scan_settings import ScanSettings

log = logging.getLogger("papierkram.documents.scan")


class ScanFeedRecognition:
    ASPECT_TOLERANCE = 0.05        # relative difference of image and page aspect ratio

    def __init__(self, settings: ScanSettings | None = None):
        self.settings = settings or ScanSettings()

    @classmethod
    def of_config(cls, config) -> "ScanFeedRecognition":
        return cls(ScanSettings.from_config(config))

    def name_matches(self, path: Path) -> bool:
        path = Path(path)
        return path.suffix.casefold() == ".pdf" and self.settings.matches(path.name)

    def is_feed(self, path: Path) -> bool:
        return self.why_not(path) is None

    def why_not(self, path: Path) -> str | None:
        """None for a scanner feed, else the German reason why it is none"""
        path = Path(path)
        if not path.is_file():
            return "keine Datei"
        if not self.name_matches(path):
            return f"Name passt nicht auf [scan] muster ({', '.join(self.settings.patterns)})"
        try:
            with ScanPdf(path) as pdf:
                if pdf.page_count == 0:
                    return "PDF ohne Seiten"
                for number in range(1, pdf.page_count + 1):
                    why = self._page(pdf, number)
                    if why is not None:
                        return f"Seite {number}: {why}"
        except (DocumentsError, OSError) as e:
            log.info("%s: not a scanner feed (%s)", path.name, e)
            return f"nicht lesbar ({e})"
        return None

    def _page(self, pdf: ScanPdf, number: int) -> str | None:
        images = pdf.raw_images(number)
        if images is None:
            return "enthält Text oder Zeichnung, nicht nur ein Bild"
        if len(images) != 1:
            return f"{len(images)} Bilder statt eines"
        width_px, height_px = pdf.image_pixels(number)
        width_pt, height_pt = pdf.size_pt(number)
        if min(width_px, height_px, width_pt, height_pt) <= 0:
            return "Bild oder Seite ohne Größe"
        image, page = width_px / height_px, width_pt / height_pt
        if all(abs(image - p) / p > self.ASPECT_TOLERANCE for p in (page, 1 / page)):     # /Rotate 90: swapped
            return "das Bild füllt die Seite nicht"
        return None
