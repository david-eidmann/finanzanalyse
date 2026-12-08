"""One value of a card in the spelling a form wants ('karten zeigen KUERZEL --feld FELD --format FORMAT').

Stored fields: a date as iso (default) / tt.mm.jjjj / ttmmjjjj; an IBAN (also each of alte_iban) as kompakt
(default) / gruppen (blocks of four) / maskiert; a list joined with ', '. Derived fields of a person: name
('Vorname Nachname'), name_voll (with titel and weitere_vornamen), name_komma ('Nachname, Vorname'),
anschrift_zeile ('Straße Nr, PLZ Ort[, Land]'), anschrift (name and address on three lines); of an account:
inhaber_namen (the holders' names from their person cards)."""
from __future__ import annotations

import datetime

from .card import Card
from .card_error import CardError


class CardFormatter:
    DATE_FORMATS = ("iso", "tt.mm.jjjj", "ttmmjjjj")
    IBAN_FORMATS = ("kompakt", "gruppen", "maskiert")
    DERIVED = {"person": ("name", "name_voll", "name_komma", "anschrift_zeile", "anschrift"),
               "konto": ("inhaber_namen",)}

    def __init__(self, cards: list[Card]):
        self.cards = {c.key: c for c in cards}

    def formats(self, card: Card, name: str) -> tuple[str, ...]:
        field = card.schema.field(name)
        kind = field.kind if field else None
        if kind == "date":
            return self.DATE_FORMATS
        if kind in ("iban", "iban_list"):
            return self.IBAN_FORMATS
        return ()

    def field_names(self, card: Card) -> list[str]:
        """every name --feld accepts for this card: its fields, the derived ones"""
        return [*card.values, *self.DERIVED[card.kind]]

    def value(self, card: Card, name: str, fmt: str | None = None) -> str:
        allowed = self.formats(card, name)
        if fmt is not None and fmt not in allowed:
            which = f"erlaubt: {', '.join(allowed)}" if allowed else "dieses Feld hat nur eine Schreibweise"
            raise CardError(f"Format {fmt!r} passt nicht zu Feld {name!r} ({which})")
        if name in self.DERIVED[card.kind]:
            text = self.derived(card, name)
        elif name in card.values:
            text = self._stored(card.values[name], allowed, fmt)
        elif card.schema.field(name) is not None:
            text = ""
        else:
            raise CardError(f"Feld {name!r} gibt es auf der Karte {card.key!r} nicht (vorhanden: "
                            f"{', '.join(self.field_names(card))})")
        if not text:
            raise CardError(f"Feld {name!r} ist auf der Karte {card.key!r} leer - setzen mit 'papierkram karten "
                            f"setzen {card.key} {name}=…'")
        return text

    def _stored(self, value, allowed: tuple[str, ...], fmt: str | None) -> str:
        if isinstance(value, list):
            return ", ".join(self._stored(v, allowed, fmt) for v in value)
        if isinstance(value, datetime.date):
            return self.date(value, fmt or "iso")
        if allowed == self.IBAN_FORMATS:
            return self.iban(value, fmt or "kompakt")
        if isinstance(value, dict):
            return ", ".join(f"{k}={self._stored(v, (), None)}" for k, v in value.items())
        if isinstance(value, bool):
            return "ja" if value else "nein"
        return str(value)

    @staticmethod
    def date(day: datetime.date, fmt: str) -> str:
        return {"iso": day.isoformat(), "tt.mm.jjjj": f"{day:%d.%m.%Y}", "ttmmjjjj": f"{day:%d%m%Y}"}[fmt]

    @staticmethod
    def iban(iban: str, fmt: str) -> str:
        if fmt == "kompakt":
            return iban
        if fmt == "maskiert":
            iban = iban[:4] + "*" * (len(iban) - 8) + iban[-4:]
        return " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))

    # --- derived fields ------------------------------------------------------------------
    def derived(self, card: Card, name: str) -> str:
        """a derived field of the card's kind ('' when the card lacks its parts)"""
        if name not in self.DERIVED[card.kind]:
            raise CardError(f"{name!r} ist kein abgeleitetes Feld einer Karte der Art {card.kind}")
        return getattr(self, "_" + name)(card)

    @staticmethod
    def _join(*parts, sep: str = " ") -> str:
        return sep.join(p for p in parts if p)

    def _name(self, card: Card) -> str:
        return self._join(card.get("vorname"), card.get("nachname"))

    def _name_voll(self, card: Card) -> str:
        return self._join(card.get("titel"), card.get("vorname"), card.get("weitere_vornamen"), card.get("nachname"))

    def _name_komma(self, card: Card) -> str:
        return self._join(card.get("nachname"), card.get("vorname"), sep=", ")

    def _street(self, card: Card) -> str:
        return self._join(card.get("strasse"), card.get("hausnummer"))

    def _town(self, card: Card) -> str:
        return self._join(card.get("plz"), card.get("ort"))

    def _anschrift_zeile(self, card: Card) -> str:
        return self._join(self._street(card), self._town(card), card.get("land"), sep=", ")

    def _anschrift(self, card: Card) -> str:
        return self._join(self._name_voll(card), self._street(card), self._town(card), card.get("land"), sep="\n")

    def _inhaber_namen(self, card: Card) -> str:
        names = []
        for key in card.get("inhaber") or []:
            person = self.cards.get(key)
            names.append(self._name(person) or key if person else key)
        return ", ".join(names)
