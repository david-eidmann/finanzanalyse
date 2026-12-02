"""What the local pre-work (no API) found out about one scanned page."""
from __future__ import annotations

from dataclasses import dataclass, field, fields

from .local_scan_error import LocalScanError


@dataclass(frozen=True)
class LocalFindings:
    """Local class, rotation and fingerprint of one page.

    rotation: degrees CLOCKWISE that must be applied to the stored page to make it upright (PDF /Rotate value);
    None = unknown. rotation_source: 'ocr' | 'profil' | 'format' | ''. rotation_sure: the source is reliable
    enough to decide (OCR, separator format); a 'profil' rotation is only a proposal.
    """

    TRENNER = "trenner"
    LEER_SICHER = "leer_sicher"
    LEER_UNSICHER = "leer_unsicher"
    SICHTSCHUTZ = "sichtschutz"
    INHALT = "inhalt"
    KINDS = (TRENNER, LEER_SICHER, LEER_UNSICHER, SICHTSCHUTZ, INHALT)
    SOURCE_OCR = "ocr"
    SOURCE_PROFILE = "profil"
    SOURCE_FORMAT = "format"
    SOURCES = (SOURCE_OCR, SOURCE_PROFILE, SOURCE_FORMAT, "")

    width_pt: float
    height_pt: float
    pixels: tuple[int, int]
    kind: str
    written: bool = False
    rotation: int | None = None
    rotation_source: str = ""
    rotation_sure: bool = False
    dhash: str = ""
    features: dict[str, float] = field(default_factory=dict)
    detector: int = 1

    def __post_init__(self):
        if self.kind not in self.KINDS:
            raise LocalScanError(f"Unbekannte Seitenklasse '{self.kind}' (erlaubt: {', '.join(self.KINDS)}).")
        if self.rotation_source not in self.SOURCES:
            raise LocalScanError(f"Unbekannte Drehungsquelle '{self.rotation_source}'.")
        if self.rotation is not None and self.rotation not in (0, 90, 180, 270):
            raise LocalScanError(f"Drehung {self.rotation} ist kein Vielfaches von 90 Grad.")

    def to_dict(self) -> dict:
        return {"width_pt": self.width_pt, "height_pt": self.height_pt, "pixels": list(self.pixels),
                "kind": self.kind, "written": self.written, "rotation": self.rotation,
                "rotation_source": self.rotation_source, "rotation_sure": self.rotation_sure,
                "dhash": self.dhash, "features": dict(sorted(self.features.items())), "detector": self.detector}

    @classmethod
    def from_dict(cls, data: dict) -> LocalFindings:
        known = {f.name for f in fields(cls)}
        unknown = set(data) - known
        if unknown:
            raise LocalScanError(f"Unbekannte Felder in den lokalen Seitenbefunden: {', '.join(sorted(unknown))}.")
        missing = {"width_pt", "height_pt", "pixels", "kind"} - set(data)
        if missing:
            raise LocalScanError(f"Fehlende Felder in den lokalen Seitenbefunden: {', '.join(sorted(missing))}.")
        values = dict(data)
        pixels = values["pixels"]
        if not (isinstance(pixels, (list, tuple)) and len(pixels) == 2):
            raise LocalScanError(f"'pixels' muss zwei Zahlen enthalten, nicht {pixels!r}.")
        values["pixels"] = (int(pixels[0]), int(pixels[1]))
        values["features"] = {str(k): float(v) for k, v in values.get("features", {}).items()}
        return cls(**values)
