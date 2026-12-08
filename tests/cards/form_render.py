"""Renders a page of a PDF with pypdfium2 the way a viewer shows a form (form fields drawn) and counts pixels in an
area given in PDF points (origin bottom left) - the tests' proof that values and the signature are visible."""
from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

SCALE = 2


def render(path: Path, page: int = 1, forms: bool = True) -> Image.Image:
    pdf = pdfium.PdfDocument(str(path))
    try:
        if forms:
            pdf.init_forms()
        return pdf[page - 1].render(scale=SCALE, may_draw_forms=forms).to_pil().convert("RGB")
    finally:
        pdf.close()


def area(image: Image.Image, rect: tuple[float, float, float, float]) -> Image.Image:
    x0, y0, x1, y1 = rect
    height = image.height / SCALE
    return image.crop((round(x0 * SCALE), round((height - y1) * SCALE), round(x1 * SCALE), round((height - y0) * SCALE)))


def dark(image: Image.Image, rect) -> int:
    """pixels darker than mid grey in rect"""
    return sum(area(image, rect).convert("L").point(lambda v: 255 if v < 128 else 0).histogram()[255:])


def bluish(image: Image.Image, rect) -> int:
    """pixels clearly blue (ballpoint ink) in rect"""
    r, g, b = area(image, rect).split()
    from PIL import ImageChops
    diff = ImageChops.subtract(b, ImageChops.lighter(r, g))
    return sum(diff.point(lambda v: 255 if v > 40 else 0).histogram()[255:])
