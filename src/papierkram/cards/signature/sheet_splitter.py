"""Splits a scanned sheet with many signatures into single ones (Pillow only, no OCR, no network).

1. Ink: InkImage gives the darkness against the local paper tone; a pixel darker than InkImage.INK is ink.
2. Grouping by the distance between strokes, not by rectangles: the ink mask is reduced to WORK_DPI, widened by
   JOIN_MM/2 in every direction and cut into connected pieces - two strokes closer than about JOIN_MM end up in the
   same signature (the dot of an i, the separate first name, a long final stroke touching its own writing), strokes
   further apart do not. Each piece keeps only its own strokes (the widened piece as a mask), so a long final
   stroke reaching over the next signature's rectangle does not drag that signature's ink along.
3. Left out: a piece whose strong ink (90th percentile of its darkness) stays below STRONG is 'blass' (grey,
   blurred show-through of the back, shadows); a piece smaller than DOT_MM in both directions or with hardly any
   ink is 'punkt' (dirt).
4. Unsure rather than merged: a piece much wider or higher than the typical one (UNSURE_FACTOR x the median) or
   one that would merge with another at NEAR_FACTOR x the joining distance is kept but marked unsure - the random
   choice of 'formular fuellen' never draws it, Gunnar looks at the overview and removes or keeps it.
5. Pen per signature: PenEstimate (stroke width and colour).

Limits: two signatures whose strokes come closer than JOIN_MM (touching or crossing) become one (marked unsure
only when it is clearly larger than the rest); a signature with a part further than JOIN_MM away from the rest
falls apart into two; ink darker than STRONG that is not a signature (a stamp, printed text, a ruled line) is
taken as a signature; the pen guess needs the resolution (PDF: known; image: stated or assumed A4)."""
from __future__ import annotations

import logging
import math
import statistics

from PIL import Image, ImageFilter

from .ink_image import InkImage
from .pen_estimate import PenEstimate
from .sheet_finding import SheetFinding

log = logging.getLogger("papierkram.cards.signature")


class SheetSplitter:
    WORK_DPI = 50
    JOIN_MM = 7.0
    NEAR_FACTOR = 1.6
    STRONG = 100
    DOT_MM = 6.0
    MIN_INK_MM2 = 4.0
    UNSURE_FACTOR = 1.7

    def __init__(self, dpi: float):
        self.dpi = float(dpi)

    def split(self, picture: Image.Image) -> list[SheetFinding]:
        ink = InkImage(picture)
        mask = ink.mask()
        factor = max(1, round(self.dpi / self.WORK_DPI))
        work_dpi = self.dpi / factor
        small_size = (math.ceil(mask.width / factor), math.ceil(mask.height / factor))
        small = mask.resize(small_size, Image.Resampling.BOX).point(lambda v: 255 if v > 0 else 0)
        labels, count = self._label(self._widen(small, self.JOIN_MM, work_dpi))
        near_labels, _ = self._label(self._widen(small, self.JOIN_MM * self.NEAR_FACTOR, work_dpi))
        findings = []
        neighbours: dict[int, set[int]] = {}
        for number in range(1, count + 1):
            region = self._region(labels, small.size, number)
            own = Image.composite(small, Image.new("L", small.size, 0), region)
            bbox = own.getbbox()
            if bbox is None:
                continue
            box = (bbox[0] * factor, bbox[1] * factor, min(mask.width, bbox[2] * factor),
                   min(mask.height, bbox[3] * factor))
            keep = region.resize((small.width * factor, small.height * factor), Image.Resampling.NEAREST).crop(box)
            finding = self._finding(ink, mask, box, keep)
            if finding.kept:
                near = near_labels[own.tobytes().index(255)]
                neighbours.setdefault(near, set()).add(len(findings))
            findings.append(finding)
        self._mark_unsure(findings, neighbours)
        findings.sort(key=lambda f: (round(f.box[1] / (self.dpi * 1.2)), f.box[0]))
        log.info("sheet split: %d places, %d signatures", len(findings), sum(f.kept for f in findings))
        return findings

    # --- steps ---------------------------------------------------------------------------
    def _finding(self, ink: InkImage, mask: Image.Image, box, keep: Image.Image) -> SheetFinding:
        width_mm = (box[2] - box[0]) * 25.4 / self.dpi
        height_mm = (box[3] - box[1]) * 25.4 / self.dpi
        own_ink = Image.composite(mask.crop(box), Image.new("L", keep.size, 0), keep)
        ink_mm2 = InkImage.count(own_ink) * (25.4 / self.dpi) ** 2
        if (width_mm < self.DOT_MM and height_mm < self.DOT_MM) or ink_mm2 < self.MIN_INK_MM2:
            return SheetFinding(SheetFinding.DOT, box)
        strong = InkImage.percentile(ink.darkness.crop(box), own_ink, 0.9)
        if strong < self.STRONG:
            return SheetFinding(SheetFinding.PALE, box)
        image = ink.cutout(box, keep)
        if image is None:
            return SheetFinding(SheetFinding.PALE, box)
        return SheetFinding(SheetFinding.SIGNATURE, box, image, PenEstimate.of(image, self.dpi))

    def _mark_unsure(self, findings: list[SheetFinding], neighbours: dict[int, set[int]]) -> None:
        kept = [f for f in findings if f.kept]
        if len(kept) >= 3:
            widths = statistics.median(f.box[2] - f.box[0] for f in kept)
            heights = statistics.median(f.box[3] - f.box[1] for f in kept)
            for f in kept:
                if f.box[2] - f.box[0] > self.UNSURE_FACTOR * widths or f.box[3] - f.box[1] > self.UNSURE_FACTOR * heights:
                    f.unsure = "deutlich größer als die übrigen - vielleicht zwei verschmolzen"
        for group in neighbours.values():
            if len(group) > 1:
                for index in group:
                    findings[index].unsure = findings[index].unsure or "dicht an einer anderen Unterschrift"

    @staticmethod
    def _widen(mask: Image.Image, distance_mm: float, dpi: float) -> Image.Image:
        radius = max(1, round(distance_mm / 2 / 25.4 * dpi))
        return mask.filter(ImageFilter.MaxFilter(2 * radius + 1))

    @staticmethod
    def _label(mask: Image.Image) -> tuple[bytearray | list[int], int]:
        """8-connected pieces of a 0/255 mask: (label per pixel, number of pieces)"""
        width, height = mask.size
        data = mask.tobytes()
        labels = [0] * (width * height)
        count = 0
        for start in range(width * height):
            if not data[start] or labels[start]:
                continue
            count += 1
            labels[start] = count
            stack = [start]
            while stack:
                index = stack.pop()
                y, x = divmod(index, width)
                for dy in (-1, 0, 1):
                    ny = y + dy
                    if ny < 0 or ny >= height:
                        continue
                    row = ny * width
                    for dx in (-1, 0, 1):
                        nx = x + dx
                        if 0 <= nx < width:
                            other = row + nx
                            if data[other] and not labels[other]:
                                labels[other] = count
                                stack.append(other)
        return labels, count

    @staticmethod
    def _region(labels, size: tuple[int, int], number: int) -> Image.Image:
        image = Image.new("L", size, 0)
        image.putdata([255 if v == number else 0 for v in labels])
        return image
