"""Test support: writes the streams of a minimal PowerPoint 97 presentation (invented text) for
OleFileBuilder.build: a DocumentContainer whose SlideListWithText holds the slides in order with their
placeholder texts, one Slide container per slide (with its free text boxes nested in a container),
a persist directory and a UserEditAtom, and the 'Current User' stream pointing to it.
slides: per slide (placeholder texts, free texts); str -> TextCharsAtom, bytes -> TextBytesAtom."""
from __future__ import annotations

import struct


class PptFileBuilder:
    @staticmethod
    def record(kind: int, data: bytes, container: bool = False, instance: int = 0) -> bytes:
        return struct.pack("<HHI", (instance << 4) | (0xF if container else 0), kind, len(data)) + data

    @classmethod
    def text(cls, value: str | bytes) -> bytes:
        if isinstance(value, bytes):
            return cls.record(0x0FA8, value)
        return cls.record(0x0FA0, value.encode("utf-16-le"))

    @classmethod
    def streams(cls, slides: list[tuple[list, list]], encrypted: bool = False) -> dict[str, bytes]:
        slide_list = b""
        for number, (placeholders, _) in enumerate(slides, start=2):
            slide_list += cls.record(0x03F3, struct.pack("<IIIII", number, 0, 0, 256 + number, 0))
            slide_list += b"".join(cls.record(0x0F9F, struct.pack("<I", 0)) + cls.text(value)
                                   for value in placeholders)
        document = cls.record(0x03E8, cls.record(0x03E9, bytes(40))
                              + cls.record(0x0FF0, slide_list, container=True), container=True)
        stream, offsets = b"", {}
        offsets[1] = len(stream)
        stream += document
        for number, (_, free) in enumerate(slides, start=2):
            offsets[number] = len(stream)
            drawing = cls.record(0xF00D, b"".join(cls.text(value) for value in free), container=True)
            stream += cls.record(0x03EE, cls.record(0x03EF, bytes(24)) + cls.record(0x040C, drawing, True), True)
        directory_offset = len(stream)
        entries = struct.pack("<I", 1 | (len(offsets) << 20)) + b"".join(
            struct.pack("<I", offsets[key]) for key in sorted(offsets))
        stream += cls.record(0x1772, entries)
        edit_offset = len(stream)
        edit = struct.pack("<IHBBIIII HH", 0, 0, 0, 3, 0, directory_offset, 1, len(offsets) + 1, 1, 0)
        stream += cls.record(0x0FF5, edit + (struct.pack("<I", 9) if encrypted else b""))
        current = cls.record(0x0FF6, struct.pack("<II I", 0x14, 0xE391C05F, edit_offset) + bytes(8))
        return {"PowerPoint Document": stream, "Current User": current}
