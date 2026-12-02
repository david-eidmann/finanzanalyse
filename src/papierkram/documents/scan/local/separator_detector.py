"""Separator slips ("Bereichstrenner"): a narrow slip of coloured paper, written on one side."""
from .page_raster import PageRaster


class SeparatorDetector:
    """Measured on 581 real pages: 10/10 slip pages found, no false hit (slips 260-262 x 572 pt, saturation
    0.28-0.38, blue and green; the next page in format/colour space was an A5 content page, saturation 0.26).
    The written side has 4400-10600 locally dark pixels at 100 dpi, the empty side at most ~400."""

    MIN_W, MAX_W = 240.0, 285.0
    MIN_H, MAX_H = 550.0, 600.0
    MIN_SATURATION = 0.2
    WRITTEN_INK_PX = 1500
    # the writing runs top to bottom: turning the stored page 270 degrees clockwise makes it upright
    ROTATION = 270

    def is_separator(self, width_pt: float, height_pt: float) -> bool:
        """The format decides (both orientations of the slip)."""
        short, long = sorted((width_pt, height_pt))
        return self.MIN_W <= short <= self.MAX_W and self.MIN_H <= long <= self.MAX_H

    def colour_confirms(self, raster: PageRaster) -> bool:
        return raster.paper_colour[1] >= self.MIN_SATURATION

    def written(self, raster: PageRaster) -> bool:
        return PageRaster.count(raster.local_ink) >= self.WRITTEN_INK_PX
