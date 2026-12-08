"""Which pen wrote a signature, from stroke width and colour together: the width is 2 x ink area / edge pixels of
the ink mask (a stroke of width w and length l has area w*l and about 2*l edge pixels), turned into millimetres
with the resolution; the colour is the mean of the fully inked pixels. A ballpoint (kuli) line is thin, often
blue; a felt pen (filzstift, Edding) line is thick and black. Thin is kuli, thick is filzstift; in between the
colour decides (blue: kuli, black: filzstift)."""
from __future__ import annotations

import dataclasses

from PIL import Image, ImageChops, ImageFilter

from .ink_image import InkImage


@dataclasses.dataclass(frozen=True)
class PenEstimate:
    THIN_MM = 0.7
    THICK_MM = 1.1

    pen: str
    width_mm: float
    colour: str          # 'blau', 'schwarz', 'farbig'

    @classmethod
    def of(cls, cutout: Image.Image, dpi: float | None) -> "PenEstimate":
        alpha = cutout.getchannel("A")
        mask = alpha.point(lambda v: 255 if v > 127 else 0)
        area = InkImage.count(mask)
        edge = InkImage.count(ImageChops.subtract(mask, mask.filter(ImageFilter.MinFilter(3))))
        width_px = 2 * area / edge if edge else 0.0
        width_mm = width_px * 25.4 / dpi if dpi else 0.0
        r, g, b = cutout.getpixel((0, 0))[:3] if cutout.width else (0, 0, 0)
        colour = cls.colour_name((r, g, b))
        if not dpi:
            pen = "unbekannt"
        elif width_mm < cls.THIN_MM:
            pen = "kuli"
        elif width_mm >= cls.THICK_MM:
            pen = "filzstift"
        else:
            pen = "kuli" if colour == "blau" else "filzstift"
        return cls(pen, round(width_mm, 2), colour)

    @staticmethod
    def colour_name(rgb: tuple[int, int, int]) -> str:
        r, g, b = rgb
        if b - max(r, g) > 25:
            return "blau"
        if max(rgb) - min(rgb) < 30:
            return "schwarz"
        return "farbig"
