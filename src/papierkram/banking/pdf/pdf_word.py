"""One word of a PDF page with its position (points, origin top left)."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True)
class PdfWord:
    text: str
    x0: float          # left edge
    x1: float          # right edge
    top: float         # upper edge, grows downwards
