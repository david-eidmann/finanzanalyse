"""An overview picture of all of a person's signatures to look through: one tile per variant on white, the
signature scaled into the tile, below it 'Nr. N · stift' (and 'unsicher')."""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFont

from .signature_variant import SignatureVariant


class ContactSheet:
    TILE = (420, 170)
    LABEL = 30
    COLUMNS = 3
    MARGIN = 12

    def render(self, items: list[tuple[SignatureVariant, Image.Image]]) -> Image.Image:
        rows = max(1, math.ceil(len(items) / self.COLUMNS))
        tile_w, tile_h = self.TILE
        sheet = Image.new("RGB", (self.COLUMNS * tile_w, rows * (tile_h + self.LABEL)), "white")
        draw = ImageDraw.Draw(sheet)
        font = ImageFont.load_default(size=18)
        for index, (variant, image) in enumerate(items):
            col, row = index % self.COLUMNS, index // self.COLUMNS
            left, top = col * tile_w, row * (tile_h + self.LABEL)
            box_w, box_h = tile_w - 2 * self.MARGIN, tile_h - 2 * self.MARGIN
            scale = min(box_w / image.width, box_h / image.height)
            shown = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))))
            sheet.paste(shown, (left + self.MARGIN, top + self.MARGIN), shown)
            draw.rectangle((left, top, left + tile_w - 1, top + tile_h + self.LABEL - 1), outline=(200, 200, 200))
            label = f"Nr. {variant.number} · {variant.pen}" + (" · unsicher" if variant.unsure else "")
            draw.text((left + self.MARGIN, top + tile_h), label, fill=(180, 0, 0) if variant.unsure else "black",
                      font=font)
        return sheet
