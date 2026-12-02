"""Page images of scanner PDFs: for the local detectors and as JPEG for an AI reader."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from .local_scan_error import LocalScanError
from .scan_pdf import ScanPdf


class PageRenderer:
    """Renders pages (page_no 1-based). Keeps the last opened PDF open, so rendering many pages of one feed
    does not reopen it; use it as a context manager or call close().

    Threads: every PDFium call runs under PdfiumLock, so one renderer per worker thread (or one shared) is safe;
    PDFium work is serialised, JPEG encoding runs in parallel. A renderer object itself is not meant to be shared
    by threads that render different PDFs at the same time (each would close the other's cached document) - give
    every thread its own PageRenderer.
    """

    def __init__(self):
        self._pdf: ScanPdf | None = None

    def __enter__(self) -> PageRenderer:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        if self._pdf is not None:
            self._pdf.close()
            self._pdf = None

    def pdf(self, pdf_path: Path) -> ScanPdf:
        path = Path(pdf_path)
        if self._pdf is None or self._pdf.path != path:
            self.close()
            self._pdf = ScanPdf(path)
        return self._pdf

    def image(self, pdf_path: Path, page_no: int, dpi: int, grayscale: bool = False) -> Image.Image:
        """The page as stored (not rotated) at dpi."""
        if dpi <= 0:
            raise LocalScanError(f"Ungültige Auflösung {dpi} dpi.")
        return self.pdf(pdf_path).render(page_no, dpi / 72, grayscale=grayscale)

    def jpeg(self, pdf_path: Path, page_no: int, long_edge: int, rotation: int = 0, quality: int = 85) -> bytes:
        """JPEG with the given long edge in px, turned `rotation` degrees clockwise (multiple of 90)."""
        return self._encode(self._upright(pdf_path, page_no, long_edge, rotation), quality)

    def jpeg_band(self, pdf_path: Path, page_no: int, long_edge: int, rotation: int, top: float, bottom: float,
                  quality: int = 90) -> bytes:
        """JPEG of a horizontal band of the page: rendered with the given long edge and turned `rotation` degrees
        clockwise like jpeg(), then cut to the rows between the fractions top and bottom (0..1) of the turned
        page - a part of the page at a higher resolution than the whole page can be sent at (small print)."""
        if not 0 <= top < bottom <= 1:
            raise LocalScanError(f"Ungültiger Ausschnitt {top}..{bottom}.")
        image = self._upright(pdf_path, page_no, long_edge, rotation)
        band = image.crop((0, int(image.height * top), image.width, int(round(image.height * bottom))))
        return self._encode(band, quality)

    def _upright(self, pdf_path: Path, page_no: int, long_edge: int, rotation: int) -> Image.Image:
        if rotation % 90:
            raise LocalScanError(f"Drehung {rotation} ist kein Vielfaches von 90 Grad.")
        if long_edge <= 0:
            raise LocalScanError(f"Ungültige Kantenlänge {long_edge} px.")
        pdf = self.pdf(pdf_path)
        width, height = pdf.size_pt(page_no)
        image = pdf.render(page_no, long_edge / max(width, height))
        if rotation % 360:
            image = image.rotate(-(rotation % 360), expand=True)
        return image

    @staticmethod
    def _encode(image: Image.Image, quality: int) -> bytes:
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=quality, optimize=True)
        return buffer.getvalue()
