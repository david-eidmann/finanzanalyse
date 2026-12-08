"""Where a signature image goes: page (1-based), lower left corner x, y and the box it is scaled into, width and an
optional height (PDF points, 1/72 inch, origin bottom left of the page). The image keeps its proportions: it
fills the width unless that would make it higher than the height, then it fills the height. On the command line:
'--unterschrift-bei SEITE,x,y,breite[,hoehe]'."""
from __future__ import annotations

import dataclasses

from .form_error import FormError


@dataclasses.dataclass(frozen=True)
class SignaturePlacement:
    page: int
    x: float
    y: float
    width: float
    height: float | None = None

    @classmethod
    def parse(cls, text: str) -> "SignaturePlacement":
        parts = [p.strip() for p in text.split(",")]
        try:
            if len(parts) not in (4, 5):
                raise ValueError
            page = int(parts[0])
            numbers = [float(p) for p in parts[1:]]
        except ValueError:
            raise FormError(f"--unterschrift-bei {text!r}: erwartet SEITE,x,y,breite[,hoehe] in PDF-Punkten, "
                            "z. B. 1,362,176,180,34") from None
        return cls.of(page, *numbers, where=f"--unterschrift-bei {text!r}")

    @classmethod
    def of(cls, page, x, y, width, height=None, where: str = "") -> "SignaturePlacement":
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            raise FormError(f"{where}: Seite {page!r} - erwartet eine Zahl ab 1")
        for label, value in (("x", x), ("y", y), ("breite", width), ("hoehe", height)):
            if value is None and label == "hoehe":
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise FormError(f"{where}: {label} {value!r} ist keine Zahl")
        if width <= 0 or (height is not None and height <= 0) or x < 0 or y < 0:
            raise FormError(f"{where}: x und y ab 0, breite und hoehe größer als 0")
        return cls(page, float(x), float(y), float(width), float(height) if height is not None else None)

    def size_for(self, pixel_width: int, pixel_height: int) -> tuple[float, float]:
        """(width, height) in points for an image of that pixel size"""
        ratio = pixel_height / pixel_width
        width, height = self.width, self.width * ratio
        if self.height is not None and height > self.height:
            height, width = self.height, self.height / ratio
        return width, height

    def describe(self) -> str:
        box = f"{self.width:g}" + (f" x {self.height:g}" if self.height else "")
        return f"Seite {self.page}, x {self.x:g}, y {self.y:g}, Fläche {box} Punkte"
