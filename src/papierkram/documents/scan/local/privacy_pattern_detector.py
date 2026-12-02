"""Envelope privacy pattern ("Sichtschutz"): one solid block of dense hatching, nothing else on the page."""
from .page_raster import PageRaster


class PrivacyPatternDetector:
    """Measured: privacy backs have 22-26 % ink in one rectangle, the ink row profile changes only 2-4 times
    (text pages: 20-150) and >20 % of the pixels are edges. 50 pages found, 30 checked by eye, all genuine."""

    MIN_INK = 0.15
    MAX_ROW_TRANSITIONS = 4
    MIN_EDGES = 0.2

    def is_privacy_pattern(self, raster: PageRaster) -> bool:
        return (raster.ink_fraction > self.MIN_INK and raster.row_transitions <= self.MAX_ROW_TRANSITIONS
                and raster.edge_fraction > self.MIN_EDGES)
