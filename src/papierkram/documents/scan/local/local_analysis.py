"""All local findings of scanner feeds: class, written side, rotation, fingerprint (no API)."""
from __future__ import annotations

import logging
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .blank_detector import BlankDetector
from .local_findings import LocalFindings
from .local_scan_error import LocalScanError
from .ocr_orientation import OcrOrientation
from .page_fingerprint import PageFingerprint
from .page_raster import DPI, PageRaster
from .privacy_pattern_detector import PrivacyPatternDetector
from .profile_orientation import ProfileOrientation
from .scan_pdf import ScanPdf
from .separator_detector import SeparatorDetector

log = logging.getLogger(__name__)


class LocalAnalysis:
    """analyse(pdf) -> one LocalFindings per page, in page order.

    use_ocr: None = use Windows OCR when available; False = profile proposal only; True = OCR required.
    OCR runs only for pages that are 'inhalt' or 'leer_unsicher' (blank-sure, privacy and separator pages need
    no reading direction). Not thread-safe as an object; analyse_many() uses processes.
    """

    DETECTOR_VERSION = 1
    OCR_KINDS = (LocalFindings.INHALT, LocalFindings.LEER_UNSICHER)

    def __init__(self, use_ocr: bool | None = None):
        if use_ocr and not OcrOrientation.available():
            raise LocalScanError("Windows-OCR wurde verlangt, ist aber nicht verfügbar "
                                 "(pip install \"papierkram[scan-ocr]\").")
        self.use_ocr = OcrOrientation.available() if use_ocr is None else use_ocr
        self._ocr = None
        self.separators = SeparatorDetector()
        self.blank = BlankDetector()
        self.privacy = PrivacyPatternDetector()
        self.profile = ProfileOrientation()
        self.fingerprint = PageFingerprint()

    @property
    def ocr(self) -> OcrOrientation:
        if self._ocr is None:
            self._ocr = OcrOrientation()
        return self._ocr

    def analyse(self, pdf_path: Path) -> list[LocalFindings]:
        with ScanPdf(pdf_path) as pdf:
            return [self.page(pdf, n) for n in range(1, pdf.page_count + 1)]

    def page(self, pdf: ScanPdf, page_no: int) -> LocalFindings:
        width, height = pdf.size_pt(page_no)
        raster = PageRaster(pdf.render(page_no, DPI / 72))
        hue, saturation, gray = raster.paper_colour
        features: dict[str, float] = {"paper_hue": hue, "paper_saturation": saturation, "paper_gray": gray,
                                      "ink_fraction": round(raster.ink_fraction, 5),
                                      "edge_fraction": round(raster.edge_fraction, 5),
                                      "row_transitions": raster.row_transitions}
        common = {"width_pt": round(width, 2), "height_pt": round(height, 2), "pixels": pdf.image_pixels(page_no),
                  "dhash": self.fingerprint.dhash(raster.gray), "detector": self.DETECTOR_VERSION}
        if self.separators.is_separator(width, height):
            features["colour_confirms"] = 1.0 if self.separators.colour_confirms(raster) else 0.0
            features.update(self.blank.measure(raster))
            return LocalFindings(kind=LocalFindings.TRENNER, written=self.separators.written(raster),
                                 rotation=SeparatorDetector.ROTATION, rotation_source=LocalFindings.SOURCE_FORMAT,
                                 rotation_sure=True, features=features, **common)
        if self.privacy.is_privacy_pattern(raster):
            kind = LocalFindings.SICHTSCHUTZ
        else:
            features.update(self.blank.measure(raster))
            kind = self.blank.classify(raster, features) or LocalFindings.INHALT
        rotation, source, sure = None, "", False
        if kind in self.OCR_KINDS:
            rotation, source, sure = self.orientation(pdf, page_no, raster, features)
        return LocalFindings(kind=kind, rotation=rotation, rotation_source=source, rotation_sure=sure,
                             features=features, **common)

    def orientation(self, pdf: ScanPdf, page_no: int, raster: PageRaster, features: dict) -> tuple:
        if self.use_ocr:
            scores = self.ocr.measure(pdf.render(page_no, OcrOrientation.DPI / 72, grayscale=True))
            features.update({f"ocr_{rot}": float(score) for rot, score in scores.items()})
            rotation = self.ocr.rotation(scores)
            if rotation is not None:
                return rotation, LocalFindings.SOURCE_OCR, True
        measured = self.profile.measure(raster)
        features.update({f"profile_{k}": float(v) for k, v in measured.items()})
        rotation = self.profile.rotation(measured)
        if rotation is not None:
            return rotation, LocalFindings.SOURCE_PROFILE, False
        return None, "", False

    @staticmethod
    def analyse_many(paths: list[Path], workers: int | None = None,
                     use_ocr: bool | None = None) -> dict[Path, list[LocalFindings]]:
        """Many feeds in parallel processes (one feed per task); result keyed by the given paths."""
        paths = [Path(p) for p in paths]
        if workers == 1 or len(paths) <= 1:
            analysis = LocalAnalysis(use_ocr)
            return {p: analysis.analyse(p) for p in paths}
        with ProcessPoolExecutor(max_workers=workers) as pool:
            results = pool.map(_analyse_one, [(p, use_ocr) for p in paths])
            return dict(zip(paths, results))


_worker_analysis: dict = {}


def _analyse_one(args: tuple[Path, bool | None]) -> list[LocalFindings]:
    path, use_ocr = args
    if use_ocr not in _worker_analysis:
        _worker_analysis[use_ocr] = LocalAnalysis(use_ocr)
    return _worker_analysis[use_ocr].analyse(path)
