"""Builds invented AcroForm PDFs for the form tests: text fields (with or without MaxLen), check boxes with the
states /Ja and /Off, optional preset values and a few drawn lines on the page (to see that a signature does not
paint them over). Built with pypdf's low-level objects only - no real form ever goes into the repo."""
from __future__ import annotations

import dataclasses
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import (ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject,
                           NumberObject, TextStringObject)

A4 = (595.0, 842.0)


@dataclasses.dataclass
class TextSpec:
    name: str
    rect: tuple[float, float, float, float]
    max_len: int | None = None
    value: str | None = None


@dataclasses.dataclass
class BoxSpec:
    name: str
    rect: tuple[float, float, float, float]
    on: str = "Ja"
    checked: bool = False


# the fields of the Generali SEPA mandate (names, lengths) at invented positions on an A4 page
SEPA_TEXT = [
    TextSpec("Vertrags_Nr", (60, 760, 300, 774)),
    TextSpec("Name_Vorname_Kontoinhaber", (60, 700, 400, 714), 42),
    TextSpec("Strasse_HSN_Kontoinhaber", (60, 680, 400, 694)),
    TextSpec("Land_Kontoinhaber", (60, 660, 90, 674)),
    TextSpec("PLZ_Kontoinhaber", (95, 660, 150, 674)),
    TextSpec("Ort_Kontoinhaber", (155, 660, 400, 674)),
    TextSpec("IBAN_Kontoinhaber", (60, 640, 400, 654)),
    TextSpec("Bank_Kontoinhaber", (60, 620, 300, 634), 30),
    TextSpec("BIC_Kontoinhaber", (305, 620, 400, 634)),
    TextSpec("Ort_Datum_Eins", (60, 178, 250, 190), 16),
    TextSpec("Ort_Datum_Zwei", (257, 178, 349, 190), 8),
    TextSpec("Name_Vorname_Antragssteller", (60, 500, 400, 514), 42),
    TextSpec("Strasse_HSN_Antragsteller", (60, 480, 400, 494)),
    TextSpec("Land__Antragssteller", (60, 460, 90, 474)),
    TextSpec("PLZ_Antragsteller", (95, 460, 150, 474)),
    TextSpec("Ort_Antragsteller", (155, 460, 400, 474)),
    TextSpec("Geb_Datum_Antragsteller", (60, 440, 150, 454), 8),
    TextSpec("Weitere_Angaben", (60, 400, 500, 414)),
]
SEPA_BOXES = [BoxSpec(f"Check Box{i}", (420 + 20 * ((i - 2) % 3), 700 if i < 5 else 500,
                                        432 + 20 * ((i - 2) % 3), 712 if i < 5 else 512)) for i in range(2, 8)]
SEPA_BOXES.insert(0, BoxSpec("Check Box1", (420, 740, 432, 752)))
SIGNATURE_LINE_Y = 177.0     # the line under the signature area, x 360..545


class FormPdfBuilder:
    def __init__(self, texts: list[TextSpec], boxes: list[BoxSpec] = (), size: tuple[float, float] = A4):
        self.texts = list(texts)
        self.boxes = list(boxes)
        self.size = size

    @classmethod
    def sepa(cls, **values) -> "FormPdfBuilder":
        """the SEPA mandate's fields; values preset some of them (field name -> text)"""
        texts = [dataclasses.replace(t, value=values.get(t.name, t.value)) for t in SEPA_TEXT]
        return cls(texts, [dataclasses.replace(b) for b in SEPA_BOXES])

    def write(self, path: Path) -> Path:
        writer = PdfWriter()
        page = writer.add_blank_page(*self.size)
        self._draw_lines(writer, page)
        font = writer._add_object(DictionaryObject({
            NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"), NameObject("/Encoding"): NameObject("/WinAnsiEncoding")}))
        fields = ArrayObject()
        annots = ArrayObject()
        for spec in self.texts:
            ref = writer._add_object(self._text(spec, page))
            fields.append(ref)
            annots.append(ref)
        for spec in self.boxes:
            ref = writer._add_object(self._box(writer, spec, page))
            fields.append(ref)
            annots.append(ref)
        page[NameObject("/Annots")] = annots
        writer._root_object[NameObject("/AcroForm")] = DictionaryObject({
            NameObject("/Fields"): fields,
            NameObject("/DA"): TextStringObject("/Helv 0 Tf 0 g"),
            NameObject("/DR"): DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/Helv"): font})}),
        })
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            writer.write(f)
        return path

    def _draw_lines(self, writer: PdfWriter, page) -> None:
        stream = DecodedStreamObject()
        stream.set_data(f"0 0 0 RG 1.2 w 360 {SIGNATURE_LINE_Y} m 545 {SIGNATURE_LINE_Y} l S\n".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)

    @staticmethod
    def _rect(rect) -> ArrayObject:
        return ArrayObject(FloatObject(v) for v in rect)

    def _text(self, spec: TextSpec, page) -> DictionaryObject:
        field = DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Tx"), NameObject("/T"): TextStringObject(spec.name),
            NameObject("/Rect"): self._rect(spec.rect), NameObject("/F"): NumberObject(4),
            NameObject("/DA"): TextStringObject("/Helv 9 Tf 0 g"), NameObject("/P"): page.indirect_reference,
        })
        if spec.max_len is not None:
            field[NameObject("/MaxLen")] = NumberObject(spec.max_len)
        if spec.value is not None:
            field[NameObject("/V")] = TextStringObject(spec.value)
        return field

    def _box(self, writer: PdfWriter, spec: BoxSpec, page) -> DictionaryObject:
        width, height = spec.rect[2] - spec.rect[0], spec.rect[3] - spec.rect[1]
        on = DecodedStreamObject()
        on.set_data(f"0 g 2 2 {width - 4} {height - 4} re f".encode("ascii"))
        off = DecodedStreamObject()
        off.set_data(b"")
        for stream in (on, off):
            stream[NameObject("/Type")] = NameObject("/XObject")
            stream[NameObject("/Subtype")] = NameObject("/Form")
            stream[NameObject("/BBox")] = self._rect((0, 0, width, height))
        state = NameObject(f"/{spec.on}") if spec.checked else NameObject("/Off")
        return DictionaryObject({
            NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/Widget"),
            NameObject("/FT"): NameObject("/Btn"), NameObject("/T"): TextStringObject(spec.name),
            NameObject("/Rect"): self._rect(spec.rect), NameObject("/F"): NumberObject(4),
            NameObject("/V"): state, NameObject("/AS"): state, NameObject("/P"): page.indirect_reference,
            NameObject("/MK"): DictionaryObject({NameObject("/BC"): ArrayObject([FloatObject(0)])}),
            NameObject("/AP"): DictionaryObject({NameObject("/N"): DictionaryObject({
                NameObject(f"/{spec.on}"): writer._add_object(on), NameObject("/Off"): writer._add_object(off)})}),
        })
