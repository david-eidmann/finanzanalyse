"""A PDF read as a form (pypdf): its AcroForm fields found through the widgets on the pages - a field's name is the
dotted path of the /T entries, /FT, /V, /MaxLen and /Ff are inherited from the parents, a check box's states are
the keys of its normal appearance. A field with several widgets (the same name on two places) is one field with
the page and rectangle of its first widget. The file is only read."""
from __future__ import annotations

import logging
from pathlib import Path

from .form_error import FormError
from .form_field import FormField

log = logging.getLogger("papierkram.cards.forms")


class PdfForm:
    RADIO_FLAG = 1 << 15
    PUSHBUTTON_FLAG = 1 << 16
    _MAX_DEPTH = 32

    def __init__(self, path: Path, reader):
        self.path = Path(path)
        self.reader = reader

    @classmethod
    def open(cls, path: Path | str) -> "PdfForm":
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError

        path = Path(path)
        if not path.is_file():
            raise FormError(f"{path}: keine Datei")
        try:
            reader = PdfReader(path)
            if reader.is_encrypted and not reader.decrypt(""):
                raise FormError(f"{path}: die PDF ist mit einem Passwort geschützt - bitte eine Fassung ohne "
                                "Passwort ablegen")
            pages = len(reader.pages)
        except (PyPdfError, OSError, ValueError) as e:
            raise FormError(f"{path}: keine lesbare PDF ({e})") from None
        if pages == 0:
            raise FormError(f"{path}: die PDF hat keine Seite")
        return cls(path, reader)

    @property
    def page_count(self) -> int:
        return len(self.reader.pages)

    def page_size(self, number: int) -> tuple[float, float]:
        box = self.reader.pages[number - 1].mediabox
        return float(box.width), float(box.height)

    def fields(self) -> list[FormField]:
        """every field with at least one widget on a page, in page and widget order"""
        found: dict[str, FormField] = {}
        for number, page in enumerate(self.reader.pages, start=1):
            for ref in page.get("/Annots") or []:
                widget = ref.get_object()
                if widget.get("/Subtype") != "/Widget":
                    continue
                field = widget if "/T" in widget else (widget.get("/Parent").get_object()
                                                       if widget.get("/Parent") is not None else None)
                if field is None:
                    continue
                name = self._name(field)
                states = self._states(widget)
                if name in found:
                    known = found[name]
                    known.states = tuple(dict.fromkeys([*known.states, *states]))
                    continue
                found[name] = FormField(
                    name=name, kind=self._kind(field), value=self._value(self._inherited(field, "/V")),
                    max_len=self._int(self._inherited(field, "/MaxLen")), states=states, page=number,
                    rect=tuple(float(v) for v in widget["/Rect"]) if "/Rect" in widget else None)
        log.debug("form %s: %d fields", self.path, len(found))
        return list(found.values())

    @classmethod
    def _name(cls, field) -> str:
        parts = []
        node, depth = field, 0
        while node is not None and depth < cls._MAX_DEPTH:
            if "/T" in node:
                parts.append(str(node["/T"]))
            parent = node.get("/Parent")
            node = parent.get_object() if parent is not None else None
            depth += 1
        return ".".join(reversed(parts))

    @classmethod
    def _inherited(cls, field, key: str):
        node, depth = field, 0
        while node is not None and depth < cls._MAX_DEPTH:
            if key in node:
                return node[key]
            parent = node.get("/Parent")
            node = parent.get_object() if parent is not None else None
            depth += 1
        return None

    def _kind(self, field) -> str:
        kind = self._inherited(field, "/FT")
        flags = self._int(self._inherited(field, "/Ff")) or 0
        if kind == "/Tx":
            return FormField.TEXT
        if kind == "/Btn":
            if flags & self.PUSHBUTTON_FLAG:
                return FormField.BUTTON
            return FormField.RADIO if flags & self.RADIO_FLAG else FormField.CHECKBOX
        if kind == "/Ch":
            return FormField.CHOICE
        if kind == "/Sig":
            return FormField.SIGNATURE
        return FormField.OTHER

    @staticmethod
    def _states(widget) -> tuple[str, ...]:
        appearance = widget.get("/AP")
        normal = appearance.get_object().get("/N") if appearance is not None else None
        normal = normal.get_object() if normal is not None else None
        if normal is None or not hasattr(normal, "keys") or hasattr(normal, "get_data"):
            return ()
        return tuple(str(k) for k in normal.keys())

    @staticmethod
    def _value(value) -> str | None:
        if value is None:
            return None
        value = value.get_object() if hasattr(value, "get_object") else value
        if isinstance(value, list):
            return ", ".join(str(v) for v in value)
        return str(value)

    @staticmethod
    def _int(value) -> int | None:
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None
