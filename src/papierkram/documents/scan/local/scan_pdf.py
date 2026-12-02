"""An opened scanner PDF: page sizes, raw image streams and rendering through pypdfium2 under the PDFium lock."""
from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
from PIL import Image

from .local_scan_error import LocalScanError
from .pdfium_lock import PdfiumLock


class ScanPdf:
    """Context manager around one PDF. page_no is 1-based everywhere."""

    def __init__(self, path: Path):
        self.path = Path(path)
        with PdfiumLock.LOCK:
            try:
                self._doc = pdfium.PdfDocument(self.path)
            except (pdfium.PdfiumError, OSError) as exc:
                raise LocalScanError(f"Der Scan '{self.path.name}' lässt sich nicht öffnen: {exc}") from exc
            self.page_count = len(self._doc)

    def __enter__(self) -> ScanPdf:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        with PdfiumLock.LOCK:
            if self._doc is not None:
                self._doc.close()
                self._doc = None

    def _page(self, page_no: int):
        if self._doc is None:
            raise LocalScanError(f"Der Scan '{self.path.name}' ist bereits geschlossen.")
        if not 1 <= page_no <= self.page_count:
            raise LocalScanError(f"Seite {page_no} gibt es in '{self.path.name}' nicht "
                                 f"(1 bis {self.page_count}).")
        return self._doc[page_no - 1]

    def size_pt(self, page_no: int) -> tuple[float, float]:
        with PdfiumLock.LOCK:
            return self._page(page_no).get_size()

    def page_key(self, page_no: int) -> str:
        """Page box and /Rotate as text (part of the content hash)."""
        with PdfiumLock.LOCK:
            page = self._page(page_no)
            width, height = page.get_size()
            return f"{width:.2f}x{height:.2f}r{page.get_rotation()}"

    def raw_images(self, page_no: int) -> list[bytes] | None:
        """Undecoded streams of the page's image objects; None when the page holds anything but images."""
        with PdfiumLock.LOCK:
            objs = list(self._page(page_no).get_objects())
            if not objs or any(o.type != pdfium_raw.FPDF_PAGEOBJ_IMAGE for o in objs):
                return None
            return [bytes(o.get_data(decode_simple=False)) for o in objs]

    def image_pixels(self, page_no: int) -> tuple[int, int]:
        """Pixel size of the (first) embedded image, (0, 0) without one."""
        with PdfiumLock.LOCK:
            for obj in self._page(page_no).get_objects():
                if obj.type == pdfium_raw.FPDF_PAGEOBJ_IMAGE:
                    return tuple(obj.get_px_size())
            return 0, 0

    def render(self, page_no: int, scale: float, grayscale: bool = False) -> Image.Image:
        with PdfiumLock.LOCK:
            bitmap = self._page(page_no).render(scale=scale, grayscale=grayscale)
            image = bitmap.to_pil()
            image.load()
        return image.convert("L" if grayscale else "RGB")
