"""Scanner-like PDFs from invented content (Pillow only): each page one embedded JPEG, like a real duplex feed.

Shared test helper of the scan package. Everything is invented: no real names, numbers or documents.

    scan = SyntheticScan(dpi=150)
    pdf = scan.pdf(tmp / "Scan2026-01-01_120000.pdf", [scan.text_page(), scan.blank_page(holes=True)])
"""
from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

A4_MM = (210, 297)
SLIP_MM = (92, 202)          # the measured separator slips: about 261 x 572 pt
BLUE_SLIP = (132, 190, 209)  # hue ~197, saturation ~0.37 (measured)
GREEN_SLIP = (169, 235, 177)  # hue ~127, saturation ~0.28 (measured)
PAPER = (252, 252, 250)

SENTENCES = [
    "Sehr geehrte Damen und Herren, wir bestätigen Ihnen den Eingang Ihrer Unterlagen.",
    "Die Beiträge für das kommende Jahr werden mit dieser Mitteilung neu festgesetzt.",
    "Bitte prüfen Sie die Angaben und senden Sie uns das Formular bis zum Monatsende zurück.",
    "Für Rückfragen stehen wir Ihnen gerne unter der oben genannten Nummer zur Verfügung.",
    "Der Betrag wird wie gewohnt von dem bei uns hinterlegten Konto abgebucht.",
    "Diese Mitteilung wurde maschinell erstellt und ist auch ohne Unterschrift gültig.",
    "Mit freundlichen Grüßen aus der Abteilung für Kundenservice und Vertragswesen.",
    "Wir danken Ihnen für Ihr Vertrauen und wünschen Ihnen eine gute Zeit.",
]


class SyntheticScan:
    """Builds page images (RGB, upright content turned into the stored orientation) and writes them as a PDF."""

    def __init__(self, dpi: int = 150, seed: int = 7, noise: bool = True):
        self.dpi = dpi
        self.noise = noise
        self.random = random.Random(seed)

    # --- helpers -------------------------------------------------------------------------------------------
    def px(self, mm: float) -> int:
        return int(round(mm / 25.4 * self.dpi))

    def font(self, size_pt: float) -> ImageFont.ImageFont:
        size = max(6, int(size_pt / 72 * self.dpi))
        try:
            return ImageFont.truetype("arial.ttf", size)
        except OSError:
            return ImageFont.load_default(size=size)

    def canvas(self, size_mm=A4_MM, colour=PAPER) -> Image.Image:
        return Image.new("RGB", (self.px(size_mm[0]), self.px(size_mm[1])), colour)

    def finish(self, image: Image.Image, rotation: int = 0) -> Image.Image:
        """rotation = degrees CLOCKWISE that make the stored page upright (the contract's convention)."""
        if self.noise:
            grain = Image.effect_noise(image.size, 6).convert("RGB")
            image = Image.blend(image, Image.eval(grain, lambda v: min(255, v + 120)), 0.04)
        return image.rotate(rotation % 360, expand=True, fillcolor=PAPER) if rotation % 360 else image

    def text_block(self, draw: ImageDraw.ImageDraw, top_mm: float, lines: int, colour=(25, 25, 25),
                   size_pt: float = 11, left_mm: float = 25) -> None:
        font = self.font(size_pt)
        y = self.px(top_mm)
        for i in range(lines):
            draw.text((self.px(left_mm), y), SENTENCES[i % len(SENTENCES)], fill=colour, font=font)
            y += int(size_pt / 72 * self.dpi * 1.6)

    def punch_holes(self, image: Image.Image) -> None:
        """Two filing holes (6 mm, 80 mm apart) at the left edge; they look grey (scanner background)."""
        draw = ImageDraw.Draw(image)
        cx = self.px(12)
        for cy_mm in (A4_MM[1] / 2 - 40, A4_MM[1] / 2 + 40):
            r, cy = self.px(3), self.px(cy_mm)
            draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(120, 120, 120))

    # --- pages ---------------------------------------------------------------------------------------------
    def text_page(self, rotation: int = 0, lines: int = 30) -> Image.Image:
        """A letter: header line, address block, body text. rotation: clockwise degrees needed to make it upright."""
        page = self.canvas()
        draw = ImageDraw.Draw(page)
        draw.text((self.px(25), self.px(20)), "Beispiel Versicherung AG", fill=(20, 20, 20), font=self.font(16))
        self.text_block(draw, 50, 4, size_pt=10)
        self.text_block(draw, 95, lines)
        return self.finish(page, rotation)

    def blank_page(self, holes: bool = False, show_through: bool = False) -> Image.Image:
        """White page; optionally filing holes and faint mirrored show-through of a letter on the other side."""
        page = self.canvas()
        if show_through:
            ghost = self.canvas()
            self.text_block(ImageDraw.Draw(ghost), 95, 25, colour=(238, 238, 236))
            page = ghost.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if holes:
            self.punch_holes(page)
        return self.finish(page)

    def note_page(self) -> Image.Image:
        """An otherwise white page with one short handwritten-looking line - must never count as blank."""
        page = self.canvas()
        self.punch_holes(page)
        ImageDraw.Draw(page).text((self.px(120), self.px(240)), "erledigt am Freitag",
                                  fill=(30, 40, 120), font=self.font(12))
        return self.finish(page)

    def faint_page(self) -> Image.Image:
        """Faded print: light grey text all over the page - must never count as blank."""
        page = self.canvas()
        self.text_block(ImageDraw.Draw(page), 40, 35, colour=(205, 205, 205))
        return self.finish(page)

    def privacy_page(self) -> Image.Image:
        """Envelope privacy pattern: one dense block of random glyph hatching, nothing else."""
        page = self.canvas()
        draw = ImageDraw.Draw(page)
        x0, y0, x1, y1 = self.px(20), self.px(85), self.px(190), self.px(180)
        step = max(1, self.px(0.35))
        for y in range(y0, y1, step):
            for x in range(x0, x1, step):
                if self.random.random() < 0.6:
                    draw.rectangle((x, y, x + step - 1, y + step - 1), fill=(35, 35, 35))
        self.punch_holes(page)
        return self.finish(page)

    def separator(self, label: str = "V1", text: str = "Beispiel Ordner", colour=BLUE_SLIP,
                  written: bool = True) -> Image.Image:
        """Narrow coloured slip; the written side carries a big label, written across the slip (the stored page
        needs 270 degrees clockwise to be upright, as measured on the real slips)."""
        upright = Image.new("RGB", (self.px(SLIP_MM[1]), self.px(SLIP_MM[0])), colour)
        if written:
            draw = ImageDraw.Draw(upright)
            draw.text((self.px(10), self.px(8)), f"Bereich: {text}", fill=(20, 20, 30), font=self.font(26))
            draw.text((self.px(60), self.px(35)), label, fill=(20, 20, 30), font=self.font(110))
        return self.finish(upright, 270)

    # --- file ----------------------------------------------------------------------------------------------
    def pdf(self, path: Path, pages: list[Image.Image], quality: int = 80) -> Path:
        """Writes the pages as one PDF, each page a single DCT (JPEG) image at self.dpi."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        first, rest = pages[0], pages[1:]
        first.save(path, "PDF", resolution=self.dpi, save_all=True, append_images=rest, quality=quality)
        return path
