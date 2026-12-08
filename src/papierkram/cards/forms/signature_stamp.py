"""Puts a signature image (RGBA PNG) onto a page of a pypdf writer: an image XObject (RGB, Flate) with its alpha as
soft mask (/SMask), drawn by a small overlay page merged onto the page (pypdf merge_page wraps the page's own
content, so nothing of it changes). Transparent where there is no ink: form lines and printed text under the
signature stay visible. Position and size: SignaturePlacement, counted from the lower left corner of the MediaBox."""
from __future__ import annotations

import zlib
from pathlib import Path

from PIL import Image

from .form_error import FormError
from .signature_placement import SignaturePlacement


class SignatureStamp:
    NAME = "/PkUnterschrift"

    def __init__(self, image_path: Path, placement: SignaturePlacement):
        self.image_path = Path(image_path)
        self.placement = placement

    def apply(self, writer) -> tuple[float, float]:
        """stamps the image; returns its (width, height) in points"""
        from pypdf import PageObject
        from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject

        placement = self.placement
        if placement.page > len(writer.pages):
            raise FormError(f"Unterschrift auf Seite {placement.page}: das Formular hat {len(writer.pages)} Seiten")
        page = writer.pages[placement.page - 1]
        box = page.mediabox
        with Image.open(self.image_path) as opened:
            image = opened.convert("RGBA")
        width, height = placement.size_for(image.width, image.height)
        if placement.x + width > float(box.width) + 0.5 or placement.y + height > float(box.height) + 0.5:
            raise FormError(f"die Unterschrift ({width:.0f} x {height:.0f} Punkte bei x {placement.x:g}, y "
                            f"{placement.y:g}) ragt über die Seite ({float(box.width):g} x {float(box.height):g})")
        mask = self._image(writer, image.getchannel("A").tobytes(), image.size, "/DeviceGray")
        picture = self._image(writer, image.convert("RGB").tobytes(), image.size, "/DeviceRGB", mask)
        x, y = placement.x + float(box.left), placement.y + float(box.bottom)
        overlay = PageObject.create_blank_page(width=float(box.right), height=float(box.top))
        overlay[NameObject("/Resources")] = DictionaryObject({
            NameObject("/XObject"): DictionaryObject({NameObject(self.NAME): picture})})
        content = DecodedStreamObject()
        content.set_data(f"q {width:.3f} 0 0 {height:.3f} {x:.3f} {y:.3f} cm {self.NAME} Do Q\n".encode("ascii"))
        overlay[NameObject("/Contents")] = writer._add_object(content)
        overlay[NameObject("/MediaBox")] = ArrayObject(box)
        page.merge_page(overlay)
        return width, height

    @staticmethod
    def _image(writer, data: bytes, size: tuple[int, int], colour_space: str, mask=None):
        from pypdf.generic import EncodedStreamObject, NameObject, NumberObject

        stream = EncodedStreamObject()
        stream._data = zlib.compress(data, 9)
        stream.update({
            NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(size[0]), NameObject("/Height"): NumberObject(size[1]),
            NameObject("/ColorSpace"): NameObject(colour_space), NameObject("/BitsPerComponent"): NumberObject(8),
            NameObject("/Filter"): NameObject("/FlateDecode")})
        if mask is not None:
            stream[NameObject("/SMask")] = mask
        return writer._add_object(stream)
