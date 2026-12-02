"""The 100-dpi raster of one page and the measurements every detector shares (Pillow only, no numpy)."""
from __future__ import annotations

import colorsys
from functools import cached_property

from PIL import Image, ImageChops, ImageFilter, ImageStat

DPI = 100           # all thresholds of the detectors are measured at this resolution
MARGIN = 0.03       # cut away scanner edge shadows for the global measurements
BLANK_MARGIN = 0.02  # margin for the local-paper (faint ink) measurements
INK_LEVEL = 60      # grey levels darker than the paper: ink
FAINT_LEVEL = 20    # grey levels darker than the local paper: faint trace
EDGE_LEVEL = 15     # neighbour difference counted as an edge


class PageRaster:
    """Lazily computed measurements of one page image (RGB, rendered at DPI)."""

    def __init__(self, rgb: Image.Image):
        self.rgb = rgb.convert("RGB")
        width, height = self.rgb.size
        self.gray = self.rgb.convert("L")
        box = (int(width * MARGIN), int(height * MARGIN), width - int(width * MARGIN), height - int(height * MARGIN))
        self.core_rgb = self.rgb.crop(box)
        self.core = self.gray.crop(box)
        self.pixel_count = self.core.width * self.core.height

    @staticmethod
    def percentile(gray: Image.Image, q: float) -> int:
        """Like numpy.percentile with 'lower' interpolation on an L image."""
        hist = gray.histogram()
        target = q / 100 * (sum(hist) - 1)
        seen = 0
        for value, n in enumerate(hist):
            seen += n
            if seen > target:
                return value
        return 255

    @staticmethod
    def values(image: Image.Image) -> list:
        """All pixel values row by row (Pillow 12+: get_flattened_data, older: getdata)."""
        flat = getattr(image, "get_flattened_data", None)
        return list(flat() if flat else image.getdata())

    @staticmethod
    def count(mask: Image.Image) -> int:
        """Set pixels of a 0/255 L mask."""
        return mask.histogram()[255]

    @cached_property
    def paper_gray(self) -> int:
        return self.percentile(self.core, 90)

    @cached_property
    def paper_colour(self) -> tuple[float, float, float]:
        """(hue degrees, saturation 0..1, grey level) of the paper: median colour of the brighter half."""
        median_gray = self.percentile(self.core, 50)
        bright = self.core.point(lambda v: 255 if v >= median_gray else 0)
        r, g, b = ImageStat.Stat(self.core_rgb, bright).median
        hue, sat, _ = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        return round(hue * 360, 1), round(sat, 3), self.paper_gray

    @cached_property
    def ink(self) -> Image.Image:
        """0/255 mask: darker than the global paper level by more than INK_LEVEL."""
        limit = self.paper_gray - INK_LEVEL
        return self.core.point(lambda v: 255 if v < limit else 0)

    @cached_property
    def ink_fraction(self) -> float:
        return self.count(self.ink) / self.pixel_count

    @cached_property
    def edge_fraction(self) -> float:
        width, height = self.core.size
        base = self.core.crop((0, 0, width - 1, height - 1))
        dx = ImageChops.difference(base, self.core.crop((1, 0, width, height - 1)))
        dy = ImageChops.difference(base, self.core.crop((0, 1, width - 1, height)))
        edges = ImageChops.lighter(dx, dy)
        hist = edges.histogram()
        return sum(hist[EDGE_LEVEL + 1:]) / ((width - 1) * (height - 1))

    @staticmethod
    def profile(mask: Image.Image, axis: str) -> list[float]:
        """Share of set pixels per row ('rows') or per column ('cols') of a 0/255 mask."""
        f = mask.convert("F")
        size = (1, mask.height) if axis == "rows" else (mask.width, 1)
        reduced = f.resize(size, Image.BOX)
        return [v / 255 for v in PageRaster.values(reduced)]

    @staticmethod
    def transitions(profile: list[float]) -> int:
        """How often the profile crosses 'has ink' (> max(0.002, half the mean))."""
        if not profile:
            return 0
        limit = max(0.002, sum(profile) / len(profile) * 0.5)
        on = [v > limit for v in profile]
        return sum(1 for a, b in zip(on, on[1:]) if a != b)

    @cached_property
    def row_transitions(self) -> int:
        return self.transitions(self.profile(self.ink, "rows"))

    @cached_property
    def local_darkness(self) -> Image.Image:
        """How much darker than the local paper each pixel is (BLANK_MARGIN crop; paper = max over 24-px blocks)."""
        width, height = self.gray.size
        core = self.gray.crop((int(width * BLANK_MARGIN), int(height * BLANK_MARGIN),
                               width - int(width * BLANK_MARGIN), height - int(height * BLANK_MARGIN)))
        small = core.resize((max(1, core.width // 24), max(1, core.height // 24)), Image.BOX)
        small = small.filter(ImageFilter.MaxFilter(3))
        paper = small.resize(core.size, Image.BILINEAR)
        return ImageChops.subtract(paper, core)

    @cached_property
    def faint(self) -> Image.Image:
        return self.local_darkness.point(lambda v: 255 if v > FAINT_LEVEL else 0)

    @cached_property
    def local_ink(self) -> Image.Image:
        return self.local_darkness.point(lambda v: 255 if v > INK_LEVEL else 0)
