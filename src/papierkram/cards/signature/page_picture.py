"""A page as a picture for the signature import: one page of a PDF rendered with pypdfium2 (RENDER_DPI) or an image
file (PNG, JPEG, … with its stated resolution, else assumed to be an A4 page across its shorter side), optionally
only an area of the page (PDF points, origin bottom left, before turning) and turned clockwise by 0/90/180/270
degrees - a sheet that lay upside down in the scanner is turned by 180."""
from __future__ import annotations

import dataclasses
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .signature_error import SignatureError


@dataclasses.dataclass
class PagePicture:
    RENDER_DPI = 200
    A4_SHORT_INCH = 210 / 25.4
    TURNS = (0, 90, 180, 270)
    MAX_PIXELS = 60_000_000

    image: Image.Image
    dpi: float
    origin: str
    dpi_assumed: bool = False     # an image file without a stated resolution: taken as an A4 page

    @classmethod
    def pdf_page_count(cls, path: Path) -> int:
        import pypdfium2 as pdfium
        try:
            pdf = pdfium.PdfDocument(str(path))
        except (pdfium.PdfiumError, OSError) as e:
            raise SignatureError(f"{path}: keine lesbare PDF ({e})") from None
        try:
            return len(pdf)
        finally:
            pdf.close()

    @classmethod
    def load(cls, path: Path, page: int | None = None, area: tuple[float, float, float, float] | None = None,
             turn: int = 0) -> "PagePicture":
        path = Path(path)
        if not path.is_file():
            raise SignatureError(f"{path}: keine Datei")
        if turn not in cls.TURNS:
            raise SignatureError(f"--drehen {turn}: erlaubt 0, 90, 180, 270")
        if path.suffix.lower() == ".pdf":
            picture = cls._pdf(path, page or 1, area)
        else:
            if page not in (None, 1) or area is not None:
                raise SignatureError(f"{path}: --seite und --bereich gelten nur für eine PDF")
            picture = cls._image(path)
        if turn:
            picture.image = picture.image.rotate(-turn, expand=True)
            picture.origin += f", gedreht um {turn} Grad"
        return picture

    @classmethod
    def _pdf(cls, path: Path, number: int, area) -> "PagePicture":
        import pypdfium2 as pdfium
        try:
            pdf = pdfium.PdfDocument(str(path))
        except (pdfium.PdfiumError, OSError) as e:
            raise SignatureError(f"{path}: keine lesbare PDF ({e})") from None
        try:
            if not 1 <= number <= len(pdf):
                raise SignatureError(f"{path}: Seite {number} gibt es nicht (die PDF hat {len(pdf)} Seiten)")
            page = pdf[number - 1]
            width, height = page.get_size()
            scale = cls.RENDER_DPI / 72
            crop = (0, 0, 0, 0)
            if area is not None:
                x0, y0, x1, y1 = area
                if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
                    raise SignatureError(f"--bereich {x0:g},{y0:g},{x1:g},{y1:g} liegt nicht auf der Seite "
                                         f"(0,0 bis {width:g},{height:g} Punkte)")
                crop = (x0, y0, width - x1, height - y1)     # left, bottom, right, top margins in points
            image = page.render(scale=scale, crop=crop, may_draw_forms=False).to_pil().convert("RGB")
        finally:
            pdf.close()
        where = f"{path.name}, Seite {number}" + (f", Bereich {','.join(f'{v:g}' for v in area)}" if area else "")
        return cls(image, cls.RENDER_DPI, where)

    @classmethod
    def _image(cls, path: Path) -> "PagePicture":
        Image.MAX_IMAGE_PIXELS = cls.MAX_PIXELS
        try:
            with Image.open(path) as opened:
                image = ImageOps.exif_transpose(opened).convert("RGB")
                stated = opened.info.get("dpi")
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
            raise SignatureError(f"{path}: kein lesbares Bild ({e})") from None
        dpi = float(stated[0]) if stated and stated[0] and float(stated[0]) > 1 else None
        if dpi is None:
            return cls(image, min(image.size) / cls.A4_SHORT_INCH, path.name, dpi_assumed=True)
        return cls(image, dpi, path.name)
