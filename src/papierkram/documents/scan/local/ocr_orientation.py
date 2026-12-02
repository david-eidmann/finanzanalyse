"""Orientation through the Windows OCR engine (Windows.Media.Ocr via the optional winrt-* packages).

Optional: without the packages (or without a German/English recogniser) available() is False and the analysis
falls back to the profile proposal. Install: pip install "papierkram[scan-ocr]".
"""
from __future__ import annotations

import asyncio
import logging
import re

from PIL import Image

from .local_scan_error import LocalScanError

log = logging.getLogger(__name__)


class OcrOrientation:
    """OCR in four orientations; score = 5 x stop-word hits + plausible words. Decided when the best score is
    >= MIN_SCORE and >= RATIO x the second. Measured on 581 real pages: 0 errors on 60 pages checked by eye,
    0.72 s per page (all four turns, 150 dpi), 18 of 467 content pages undecided."""

    DPI = 150
    MIN_SCORE = 15
    RATIO = 2.5
    STOP_WORDS = frozenset("""der die das und ist für mit von zu den im ein eine einer eines nicht sie ihre ihr ihren
        wir auf bei des dem an auch als oder sind wird werden nach vom zum zur sehr herr frau bitte uns unser über
        aus wie wenn dass bis es um am diese dieser haben hat kann sowie so noch the and of to in for is on your
        you""".split())
    WORD = re.compile(r"^[A-Za-zÄÖÜäöüß][a-zäöüß]{2,}[.,:;]?$")
    LANGUAGES = ("de-DE", "en-US")
    _available: bool | None = None

    def __init__(self):
        if not self.available():
            raise LocalScanError("Windows-OCR ist nicht verfügbar (Pakete winrt-* oder Erkenner fehlen).")
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine
        tags = [lang.language_tag for lang in OcrEngine.available_recognizer_languages]
        tag = next(t for t in self.LANGUAGES if t in tags)
        self._engine = OcrEngine.try_create_from_language(Language(tag))
        self._max_dim = OcrEngine.max_image_dimension

    @classmethod
    def available(cls) -> bool:
        """True when the winrt packages import and a German or English recogniser is installed (cached)."""
        if cls._available is None:
            try:
                from winrt.windows.media.ocr import OcrEngine  # noqa: F401 (optional dependency)
                import winrt.windows.graphics.imaging  # noqa: F401
                import winrt.windows.storage.streams  # noqa: F401
                import winrt.windows.globalization  # noqa: F401
                tags = [lang.language_tag for lang in OcrEngine.available_recognizer_languages]
                cls._available = any(t in tags for t in cls.LANGUAGES)
            except Exception as exc:  # ImportError, or a WinRT error on a system without the OCR component
                log.info("Windows-OCR nicht verfügbar: %s", exc)
                cls._available = False
        return cls._available

    def words(self, image: Image.Image) -> list[str]:
        from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
        from winrt.windows.storage.streams import DataWriter
        if max(image.size) > self._max_dim:
            factor = self._max_dim / max(image.size)
            image = image.resize((int(image.width * factor), int(image.height * factor)), Image.LANCZOS)
        rgba = image.convert("RGBA")
        writer = DataWriter()
        writer.write_bytes(rgba.tobytes("raw", "BGRA"))
        bitmap = SoftwareBitmap.create_copy_from_buffer(writer.detach_buffer(), BitmapPixelFormat.BGRA8,
                                                        rgba.width, rgba.height, BitmapAlphaMode.PREMULTIPLIED)

        async def recognise():
            return await self._engine.recognize_async(bitmap)

        result = asyncio.run(recognise())
        return [w.text for line in result.lines for w in line.words]

    def score(self, words: list[str]) -> int:
        stop = sum(1 for w in words if w.lower().strip(".,:;") in self.STOP_WORDS)
        good = sum(1 for w in words if self.WORD.match(w))
        return 5 * stop + good

    def measure(self, image: Image.Image) -> dict[int, int]:
        """Score per clockwise rotation applied to the stored page (image at DPI, grey)."""
        return {rot: self.score(self.words(image.rotate(-rot, expand=True))) for rot in (0, 90, 180, 270)}

    def rotation(self, scores: dict[int, int]) -> int | None:
        """Degrees clockwise that make the page upright, None when undecided."""
        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        best, second = ranked[0], ranked[1]
        if best[1] >= self.MIN_SCORE and best[1] >= self.RATIO * max(second[1], 1):
            return best[0]
        return None
