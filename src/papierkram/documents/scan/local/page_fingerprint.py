"""Perceptual fingerprint (dHash) of a page: a proposal for duplicates only."""
from PIL import Image

from .page_raster import PageRaster


class PageFingerprint:
    """256-bit difference hash of the whole grey page, as 64 hex chars. Measured: pages of the same form
    (payslips of different months) differ by only 2-13 bits, so a small distance is a hint, never a decision."""

    SIZE = 16

    def dhash(self, image: Image.Image) -> str:
        small = image.convert("L").resize((self.SIZE + 1, self.SIZE), Image.LANCZOS)
        px = PageRaster.values(small)
        bits = 0
        for y in range(self.SIZE):
            row = px[y * (self.SIZE + 1):(y + 1) * (self.SIZE + 1)]
            for x in range(self.SIZE):
                bits = (bits << 1) | (row[x + 1] > row[x])
        return f"{bits:0{self.SIZE * self.SIZE // 4}x}"

    @staticmethod
    def distance(a: str, b: str) -> int:
        return (int(a, 16) ^ int(b, 16)).bit_count()
