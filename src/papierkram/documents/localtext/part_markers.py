"""The markers of sheets and slides in a local transcript, drawn like the page markers of a PDF.

Rules: '<!-- Blatt N: name -->' and '<!-- Folie N -->'; the name never holds '--' or a line break (it
could close the comment); neither marker may ever match PageMarkers.PATTERN (a test asserts it), so a
sheet or slide is never taken for a PDF page."""
from __future__ import annotations

import re


class PartMarkers:
    @classmethod
    def sheet(cls, number: int, name: str = "") -> str:
        clean = re.sub(r"-{2,}", "-", re.sub(r"\s+", " ", name)).strip()
        return f"<!-- Blatt {number}: {clean} -->" if clean else f"<!-- Blatt {number} -->"

    @classmethod
    def slide(cls, number: int) -> str:
        return f"<!-- Folie {number} -->"
