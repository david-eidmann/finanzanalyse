"""Checks the raw table of a card file (or of a card about to be written) against its schema and turns it into
a Card: every known field normalised (CardField), an empty value dropped, free extra fields kept unchanged.
Any fault is a CardError naming the file and the field."""
from __future__ import annotations

from pathlib import Path

from .card import Card
from .card_error import CardError
from .card_field import CardField
from .card_schema import CardSchema


class CardValidator:
    def __init__(self, schema: CardSchema):
        self.schema = schema

    def card(self, raw: dict, path: Path, comments: tuple[str, ...] = ()) -> Card:
        key = path.stem
        if not CardField.KUERZEL.match(key):
            raise CardError(f"{path}: der Dateiname {key!r} ist kein gültiges Kürzel (Kleinbuchstaben a-z, "
                            "Ziffern, '_') - bitte die Datei umbenennen")
        values = {}
        for name, value in raw.items():
            field = self.schema.field(name)
            if field is None:
                values[name] = value
                continue
            try:
                normalized = field.normalize(value)
            except ValueError as e:
                raise CardError(f"{path}, Feld {name!r}: {e}") from None
            if normalized is not None:
                values[name] = normalized
        stated = values.get("kuerzel")
        if stated is not None and stated != key:
            raise CardError(f"{path}, Feld 'kuerzel': {stated!r} passt nicht zum Dateinamen {key!r} "
                            "- Kürzel und Dateiname müssen gleich sein")
        values["kuerzel"] = key
        if values.get("iban") and values.get("alte_iban"):   # the current IBAN is not a former one
            values["alte_iban"] = [i for i in values["alte_iban"] if i != values["iban"]]
            if not values["alte_iban"]:
                del values["alte_iban"]
        return Card(self.schema, key, values, path, comments)
