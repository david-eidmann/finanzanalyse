"""One card as read from (or about to be written to) its file: the schema, the checked values of the known
fields, the free extra fields exactly as the file has them and the file's comments."""
from __future__ import annotations

import dataclasses
import datetime
from pathlib import Path

from .card_schema import CardSchema


@dataclasses.dataclass
class Card:
    schema: CardSchema
    key: str
    values: dict              # known fields (normalised) and extra fields (as read), no empty values
    path: Path
    comments: tuple[str, ...] = ()   # Gunnar's '#' notes from the file; a program write keeps them at the top

    @property
    def kind(self) -> str:
        return self.schema.kind

    def get(self, name: str):
        return self.values.get(name)

    def known(self) -> dict:
        """the known fields in schema order"""
        return {n: self.values[n] for n in self.schema.field_names if n in self.values}

    def extras(self) -> dict:
        """the free extra fields in file order"""
        return {n: v for n, v in self.values.items() if self.schema.field(n) is None}

    def ibans(self) -> list[str]:
        """current and former IBANs of an account card (empty for a person)"""
        return ([self.values["iban"]] if self.values.get("iban") else []) + list(self.values.get("alte_iban") or [])

    def title(self) -> str:
        """a short German description for lists: 'Hans Muster (vater)', 'Sparkasse giro'"""
        if self.kind == "person":
            name = " ".join(p for p in (self.get("vorname"), self.get("nachname")) if p) or "(ohne Namen)"
            return f"{name} ({self.get('rolle')})" if self.get("rolle") else name
        bank = self.get("bank_kurz") or self.get("bank") or "(ohne Bank)"
        return " ".join(p for p in (bank, self.get("art"), self.get("zweck")) if p)

    def as_json(self) -> dict:
        return {"kuerzel": self.key, "art": self.kind, "datei": str(self.path),
                "felder": self._plain(self.known()), "zusatzfelder": self._plain(self.extras())}

    @classmethod
    def _plain(cls, value):
        if isinstance(value, dict):
            return {k: cls._plain(v) for k, v in value.items()}
        if isinstance(value, list):
            return [cls._plain(v) for v in value]
        if isinstance(value, (datetime.date, datetime.datetime, datetime.time)):
            return value.isoformat()
        return value
