"""Ink on paper, separated (Pillow only): the darkness of every pixel against the local paper tone (a coarse
maximum filter of the grey image follows uneven scan light and grey paper), a binary ink mask, and a cut-out as
RGBA - one uniform ink colour (the mean of the fully inked pixels) with the darkness as alpha, so paper, grey and
faint show-through become transparent and the strokes keep their soft edges. Form lines under a placed signature
therefore stay visible."""
from __future__ import annotations

import math

from PIL import Image, ImageChops, ImageFilter, ImageStat


class InkImage:
    INK = 45          # darkness (0-255) from which a pixel counts as ink
    SOLID = 110       # darkness of a fully opaque pixel
    TRIM = 40         # alpha above which a pixel keeps the cut-out from being trimmed
    PAD = 3           # pixels of margin around a trimmed cut-out
    GRID = 200        # the paper tone is estimated on about GRID cells along the longer side

    def __init__(self, picture: Image.Image):
        self.rgb = picture.convert("RGB")
        self.gray = self.rgb.convert("L")
        self.darkness = self._darkness()

    @property
    def size(self) -> tuple[int, int]:
        return self.rgb.size

    def _darkness(self) -> Image.Image:
        width, height = self.gray.size
        factor = max(1, math.ceil(max(width, height) / self.GRID))
        small = self.gray.resize((math.ceil(width / factor), math.ceil(height / factor)), Image.Resampling.BOX)
        paper = small.filter(ImageFilter.MaxFilter(5)).resize((width, height), Image.Resampling.BILINEAR)
        return ImageChops.subtract(paper, self.gray)

    def mask(self, threshold: int | None = None) -> Image.Image:
        """255 where the pixel is ink, else 0"""
        limit = self.INK if threshold is None else threshold
        return self.darkness.point(lambda v: 255 if v > limit else 0)

    def alpha(self) -> Image.Image:
        span = self.SOLID - self.INK
        return self.darkness.point(lambda v: 0 if v <= self.INK else min(255, (v - self.INK) * 255 // span))

    def cutout(self, box: tuple[int, int, int, int] | None = None, keep: Image.Image | None = None) -> Image.Image | None:
        """the ink of box (all of the picture by default) as a trimmed RGBA image; keep (mode L, size of box) limits
        it to one signature's strokes; None when there is no ink"""
        box = box or (0, 0, *self.size)
        alpha = self.alpha().crop(box)
        if keep is not None:
            alpha = ImageChops.multiply(alpha, keep)
        bbox = alpha.point(lambda v: 255 if v > self.TRIM else 0).getbbox()
        if bbox is None:
            return None
        left, top, right, bottom = bbox
        bbox = (max(0, left - self.PAD), max(0, top - self.PAD), min(alpha.width, right + self.PAD),
                min(alpha.height, bottom + self.PAD))
        alpha = alpha.crop(bbox)
        rgb = self.rgb.crop(box).crop(bbox)
        colour = self.ink_colour(rgb, alpha)
        out = Image.new("RGBA", alpha.size, (*colour, 0))
        out.putalpha(alpha)
        return out

    @staticmethod
    def ink_colour(rgb: Image.Image, alpha: Image.Image) -> tuple[int, int, int]:
        solid = alpha.point(lambda v: 255 if v >= 250 else 0)
        if solid.getbbox() is None:
            solid = alpha.point(lambda v: 255 if v > 0 else 0)
        return tuple(round(c) for c in ImageStat.Stat(rgb, mask=solid).mean[:3])

    @staticmethod
    def percentile(image: Image.Image, mask: Image.Image, share: float) -> int:
        """the value below which `share` of the masked pixels of a mode L image lie"""
        histogram = image.histogram(mask=mask)
        total = sum(histogram)
        if not total:
            return 0
        running = 0
        for value, count in enumerate(histogram):
            running += count
            if running >= share * total:
                return value
        return 255

    @staticmethod
    def count(mask: Image.Image) -> int:
        """pixels > 0 of a mode L mask"""
        return sum(mask.histogram()[1:])
