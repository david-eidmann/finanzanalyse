"""Blank pages: 'leer_sicher' (never a content page), 'leer_unsicher' (the AI decides), else content."""
from __future__ import annotations

from .ink_components import InkComponents
from .page_raster import PageRaster


class BlankDetector:
    """Traces = pixels more than 20 grey levels darker than the local paper; punch holes are removed first.

    Hard rule: no page with content may be 'leer_sicher'. Measured on 581 real pages: 18 leer_sicher, all checked
    by eye, 0 content pages (the traces left are mirrored show-through and creases). Faint print, a light-pen note,
    a stamp or a pasted receipt land in 'leer_unsicher' or content, never in leer_sicher.
    """

    MAX_PAPER_SATURATION = 0.08   # leer_sicher only on white paper ...
    MIN_PAPER_GRAY = 225          # ... that is light
    SURE_MAX_TRACE_PX = 700
    SURE_MAX_LARGEST = 120
    SURE_MAX_INK_PX = 40
    UNSURE_MAX_TRACE_PX = 8000
    UNSURE_MAX_INK_PX = 3000
    MAX_COMPONENT_PX = 30000      # above: certainly not blank, skip the component analysis

    def measure(self, raster: PageRaster) -> dict[str, float]:
        faint = raster.faint
        local_ink = raster.local_ink
        faint_px = PageRaster.count(faint)
        ink_px = PageRaster.count(local_ink)
        features = {"faint_px": faint_px, "local_ink_px": ink_px}
        if faint_px > self.MAX_COMPONENT_PX:
            features.update(n_holes=-1, rest_faint_px=faint_px, rest_largest=-1, rest_ink_px=ink_px)
            return features
        holes, rest = InkComponents(faint).split()
        hole_ink = sum(PageRaster.count(local_ink.crop((c["x0"], c["y0"], c["x0"] + c["w"], c["y0"] + c["h"])))
                       for c in holes)
        features.update(n_holes=len(holes), rest_faint_px=sum(c["n"] for c in rest),
                        rest_largest=max((c["n"] for c in rest), default=0), rest_ink_px=ink_px - hole_ink)
        return features

    def classify(self, raster: PageRaster, features: dict[str, float]) -> str | None:
        """'leer_sicher', 'leer_unsicher' or None (content)."""
        _, saturation, gray = raster.paper_colour
        white = saturation < self.MAX_PAPER_SATURATION and gray >= self.MIN_PAPER_GRAY
        if (white and features["rest_faint_px"] <= self.SURE_MAX_TRACE_PX
                and 0 <= features["rest_largest"] <= self.SURE_MAX_LARGEST
                and features["rest_ink_px"] <= self.SURE_MAX_INK_PX):
            return "leer_sicher"
        if features["rest_faint_px"] <= self.UNSURE_MAX_TRACE_PX and features["rest_ink_px"] <= self.UNSURE_MAX_INK_PX:
            return "leer_unsicher"
        return None
