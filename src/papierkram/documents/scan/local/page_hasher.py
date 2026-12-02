"""Content key of every page of a scanner PDF, independent of the PDFium version."""
import hashlib
from pathlib import Path

from .scan_pdf import ScanPdf


class PageHasher:
    """SHA-256 (hex) per page.

    Normal case (every page of a scanner feed is one embedded JPEG): over a tag, the page box/rotation and the
    raw, undecoded image stream(s) - ~1.5 ms per page, no decoding, no PDFium rendering involved.
    Fallback (a page with anything but images): over another tag and the RGB pixels rendered at RENDER_DPI. The two
    tags make sure a key of one kind can never equal a key of the other kind; both stay plain 64-char hex.
    """

    IMAGE_TAG = b"papierkram-scan-page-image-v1\n"
    RENDER_TAG = b"papierkram-scan-page-render-v1\n"
    RENDER_DPI = 100

    def hashes(self, pdf_path: Path) -> list[str]:
        with ScanPdf(pdf_path) as pdf:
            return [self.page_hash(pdf, n) for n in range(1, pdf.page_count + 1)]

    def page_hash(self, pdf: ScanPdf, page_no: int) -> str:
        streams = pdf.raw_images(page_no)
        if streams is not None:
            digest = hashlib.sha256(self.IMAGE_TAG)
            digest.update(pdf.page_key(page_no).encode())
            for stream in streams:
                digest.update(len(stream).to_bytes(8, "big"))
                digest.update(stream)
            return digest.hexdigest()
        image = pdf.render(page_no, self.RENDER_DPI / 72)
        digest = hashlib.sha256(self.RENDER_TAG)
        digest.update(pdf.page_key(page_no).encode())
        digest.update(f"{image.width}x{image.height}".encode())
        digest.update(image.tobytes())
        return digest.hexdigest()
