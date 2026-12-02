"""Small upright JPEG previews of scanned pages for the review page, cached on disk below
scan/vorschau/<hh>/<hash>_<rotation>_<edge>.jpg (a cache: deleting the folder only makes the next page build
slower). Each page is rendered once per rotation and size, from the kept raw feed (PageRenderer, which takes
the PDFium lock itself)."""
from __future__ import annotations

from pathlib import Path

from ....core.atomic_writer import AtomicWriter
from ..local.page_renderer import PageRenderer
from ..scan_paths import ScanPaths


class ThumbnailCache:
    DIR = "vorschau"
    EDGE = 300              # long edge in px of a normal preview
    LARGE = 700             # unclear pages: larger, so Gunnar can read them on the page
    QUALITY = 55

    def __init__(self, paths: ScanPaths, renderer: PageRenderer):
        self.root = paths.root / self.DIR
        self.renderer = renderer
        self.rendered = 0           # pages rendered in this build (the rest came from the cache)

    def file(self, page_hash: str, rotation: int, edge: int) -> Path:
        return self.root / page_hash[:2] / f"{page_hash}_{rotation % 360}_{edge}.jpg"

    def jpeg(self, page_hash: str, raw_pdf: Path, page_no: int, rotation: int, edge: int = EDGE) -> bytes:
        path = self.file(page_hash, rotation, edge)
        if path.is_file():
            return path.read_bytes()
        data = self.renderer.jpeg(raw_pdf, page_no, edge, rotation % 360, self.QUALITY)
        AtomicWriter(path).write_bytes(data)
        self.rendered += 1
        return data
