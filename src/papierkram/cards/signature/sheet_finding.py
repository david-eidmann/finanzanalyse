"""What the sheet import found at one place of the sheet: a signature (kept, maybe unsure) or something left out
(pale: show-through from the back or a grey shadow; dot: dirt or a speck). Position in pixels of the (turned)
page."""
from __future__ import annotations

import dataclasses

from PIL import Image

from .pen_estimate import PenEstimate


@dataclasses.dataclass
class SheetFinding:
    SIGNATURE = "unterschrift"
    PALE = "blass"
    DOT = "punkt"

    status: str
    box: tuple[int, int, int, int]
    image: Image.Image | None = None
    pen: PenEstimate | None = None
    unsure: str = ""                 # why the import is unsure, '' when it is not
    page: int | None = None

    @property
    def kept(self) -> bool:
        return self.status == self.SIGNATURE
