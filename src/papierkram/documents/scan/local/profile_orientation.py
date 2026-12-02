"""Orientation from ink profiles (Pillow only): a proposal, never a decision."""
from __future__ import annotations

from .page_raster import PageRaster


class ProfileOrientation:
    """Text lines make the ink profile across them alternate strongly -> axis. Upright Latin text has the ink
    centroid of each line band BELOW the band middle (measured) -> 0 vs 180.

    Measured against the OCR verdict on 450 pages: 78 % right without abstention; with the abstention below
    253 right, 32 wrong, 165 undecided. Use only as a proposal (rotation_sure False).
    """

    MIN_ASYMMETRY = 0.01
    MIN_LINES = 5
    LINE_MIN_PX, LINE_MAX_PX = 6, 30

    def measure(self, raster: PageRaster) -> dict[str, float]:
        rows = PageRaster.profile(raster.ink, "rows")
        cols = PageRaster.profile(raster.ink, "cols")
        alt_h, alt_v = self.alternation(rows), self.alternation(cols)
        horizontal = alt_h >= alt_v
        asym, lines = self.line_asymmetry(rows if horizontal else cols)
        return {"alt_h": round(alt_h, 4), "alt_v": round(alt_v, 4), "asym": round(asym, 4), "nlines": lines,
                "horizontal": 1.0 if horizontal else 0.0}

    def rotation(self, measured: dict[str, float]) -> int | None:
        """Degrees clockwise that make the page upright, None when undecided."""
        if abs(measured["asym"]) < self.MIN_ASYMMETRY or measured["nlines"] < self.MIN_LINES:
            return None
        if measured["horizontal"]:
            return 0 if measured["asym"] > 0 else 180
        # profile along the page width: 'top of the line' = left side of the page
        return 90 if measured["asym"] > 0 else 270

    @staticmethod
    def alternation(profile: list[float]) -> float:
        total = sum(profile)
        if total <= 0:
            return 0.0
        return sum(abs(b - a) for a, b in zip(profile, profile[1:])) / total

    def line_asymmetry(self, profile: list[float]) -> tuple[float, int]:
        values, weights = [], []
        y, n = 0, len(profile)
        while y < n:
            if profile[y] <= 0.01:
                y += 1
                continue
            y0 = y
            while y < n and profile[y] > 0.01:
                y += 1
            h = y - y0
            if self.LINE_MIN_PX <= h <= self.LINE_MAX_PX:
                band = profile[y0:y]
                mass = sum(band)
                centre = sum(v * i for i, v in enumerate(band)) / mass
                values.append((centre - (h - 1) / 2) / h)
                weights.append(mass)
        if not values:
            return 0.0, 0
        return sum(v * w for v, w in zip(values, weights)) / sum(weights), len(values)
