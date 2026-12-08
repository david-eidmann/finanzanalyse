"""The 'feld=wert' arguments of 'karten neu' and 'karten setzen' as changes to a card.

Rules (docs/karten.md): an empty value ('notiz=') removes the field. A list field (aliase, inhaber, alte_iban)
takes several entries separated by commas ('inhaber=ich,ehefrau'); naming the same list field again adds
further entries ('aliase=Hans Muster' 'aliase=H. Muster'), and the given entries replace the field's list.
A text field named twice is an error. Names the schema does not know become free extra fields (text)."""
from __future__ import annotations

import re

from .card_error import CardError
from .card_schema import CardSchema


class CardAssignments:
    _NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")

    def __init__(self, schema: CardSchema):
        self.schema = schema

    def parse(self, args: list[str]) -> dict:
        """field -> new raw value (str, list of str) or None (remove)"""
        changes: dict = {}
        for arg in args:
            name, sep, value = arg.partition("=")
            name = name.strip()
            if not sep or not self._NAME.match(name):
                raise CardError(f"{arg!r}: erwartet feld=wert (Feldname aus a-z, 0-9, '_', z. B. vorname=Hans)")
            if name == "kuerzel":
                raise CardError("das Kürzel ist der Dateiname und lässt sich nicht setzen - umbenennen mit "
                                "'papierkram karten umbenennen ALT NEU'")
            field = self.schema.field(name)
            if field is not None and field.is_list:
                entries = [e.strip() for e in value.split(",") if e.strip()]
                if name in changes and changes[name] is not None:
                    changes[name] += entries
                else:
                    changes[name] = entries or None
                continue
            if name in changes:
                raise CardError(f"Feld {name!r} ist zweimal angegeben")
            changes[name] = value.strip() or None
        return changes
