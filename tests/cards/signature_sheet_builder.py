"""Invented signature sheets for the tests: scribbles that look like signatures (a written part of two or three
separate strokes, a dot above and a long final stroke to the right that crosses the writing), thin blue ballpoint
and thick black felt pen, scattered in two loose columns on an A4 page, grey blurred shadows (show-through of a
felt pen from the back) and dirt dots, optionally upside down. Positions in PDF points (72 per inch, origin top
left of the page as drawn) - nothing here is anybody's real signature."""
from __future__ import annotations

import dataclasses
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

A4_PT = (595, 842)
BLUE = (35, 60, 165)
BLACK = (20, 20, 20)


@dataclasses.dataclass(frozen=True)
class Scribble:
    x: float              # left, points
    y: float              # top, points
    width: float          # points (the final stroke reaches this far)
    height: float = 50.0
    pen: str = "kuli"     # 'kuli' (thin blue) or 'filzstift' (thick black)
    seed: int = 1


# the layout of the coordinator's real sheet, re-created: 2 felt pen and 7 ballpoint signatures, 150-350 pt wide,
# two loose columns; the long final stroke of a left one reaches over the start of the right column
SCATTERED = [
    Scribble(40, 60, 330, pen="filzstift", seed=1),
    Scribble(330, 150, 220, seed=2),
    Scribble(50, 210, 260, seed=3),
    Scribble(300, 300, 250, seed=4),
    Scribble(45, 360, 300, pen="filzstift", seed=5),
    Scribble(340, 450, 180, seed=6),
    Scribble(60, 520, 200, seed=7),
    Scribble(310, 600, 240, seed=8),
    Scribble(70, 680, 160, seed=9),
]


class SignatureSheetBuilder:
    def __init__(self, dpi: int = 150):
        self.dpi = dpi
        self.scale = dpi / 72

    def page(self, scribbles=SCATTERED, shadows: list[tuple[float, float]] = (), dots: list[tuple[float, float]] = (),
             upside_down: bool = False) -> Image.Image:
        size = (round(A4_PT[0] * self.scale), round(A4_PT[1] * self.scale))
        page = Image.new("RGB", size, (250, 249, 245))
        for x, y in shadows:
            self._shadow(page, x, y)
        draw = ImageDraw.Draw(page)
        for s in scribbles:
            self.draw(draw, s)
        for x, y in dots:
            r = 0.6 * self.scale
            draw.ellipse((x * self.scale - r, y * self.scale - r, x * self.scale + r, y * self.scale + r), fill=BLACK)
        return page.rotate(180) if upside_down else page

    def single(self, scribble: Scribble = Scribble(10, 10, 200)) -> Image.Image:
        """one signature on a small piece of grey-white paper"""
        size = (round((scribble.width + 20) * self.scale), round((scribble.height + 30) * self.scale))
        page = Image.new("RGB", size, (236, 236, 232))
        self.draw(ImageDraw.Draw(page), scribble)
        return page

    def write_pdf(self, path: Path, pages: list[Image.Image]) -> Path:
        pages[0].save(path, "PDF", resolution=self.dpi, save_all=True, append_images=pages[1:])
        return path

    def draw(self, draw: ImageDraw.ImageDraw, s: Scribble) -> None:
        colour, width = (BLUE, max(2, round(0.4 / 25.4 * self.dpi))) if s.pen == "kuli" else \
            (BLACK, round(2.0 / 25.4 * self.dpi))
        k = self.scale
        writing = s.width * 0.6
        # two or three words of loops, separated by small gaps
        words = 2 + s.seed % 2
        gap = 6.0
        word_width = (writing - gap * (words - 1)) / words
        for w in range(words):
            left = s.x + w * (word_width + gap)
            points = []
            for i in range(41):
                t = i / 40
                px = left + t * word_width
                py = s.y + s.height * 0.45 + math.sin(t * math.pi * (5 + s.seed % 3) + w) * s.height * 0.25 \
                    - math.sin(t * math.pi) * s.height * 0.12
                points.append((px * k, py * k))
            draw.line(points, fill=colour, width=width, joint="curve")
        # the dot of an i, 4 points above the writing
        dot_x, dot_y, r = s.x + word_width * 0.5, s.y + s.height * 0.08, max(1.2, width / k * 0.8)
        draw.ellipse(((dot_x - r) * k, (dot_y - r) * k, (dot_x + r) * k, (dot_y + r) * k), fill=colour)
        # the long final stroke: from inside the writing, crossing it, out to the full width
        draw.line([((s.x + writing * 0.3) * k, (s.y + s.height * 0.85) * k),
                   ((s.x + writing) * k, (s.y + s.height * 0.6) * k),
                   ((s.x + s.width) * k, (s.y + s.height * 0.7) * k)], fill=colour, width=width, joint="curve")

    def _shadow(self, page: Image.Image, x: float, y: float) -> None:
        """a grey, blurred mirror image of a felt pen signature, as it shows through from the back"""
        layer = Image.new("RGB", page.size, (255, 255, 255))
        self.draw(ImageDraw.Draw(layer), Scribble(x, y, 260, pen="filzstift", seed=11))
        layer = layer.transpose(Image.Transpose.FLIP_LEFT_RIGHT).filter(ImageFilter.GaussianBlur(3 * self.scale))
        grey = layer.point(lambda v: 255 - (255 - v) * 85 // 255)    # only a faint shade of the ink
        page.paste(Image.composite(grey, page, grey.convert("L").point(lambda v: 255 if v < 250 else 0)))
