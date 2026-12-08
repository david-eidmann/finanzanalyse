"""Creates, changes and removes cards. Every change runs through the same check as a file read
(CardValidator) plus the checks across cards: the kuerzel and every IBAN on one card only, the holders
(inhaber) of an account card are existing person cards; a person still named as holder cannot be removed."""
from __future__ import annotations

from .card import Card
from .card_error import CardError
from .card_field import CardField
from .card_schema import CardSchema
from .card_store import CardStore
from .card_validator import CardValidator


class CardEditor:
    def __init__(self, store: CardStore):
        self.store = store

    def create(self, kind: str, key: str, changes: dict) -> Card:
        schema = CardSchema.of(kind)
        if not CardField.KUERZEL.match(key):
            raise CardError(f"{key!r} ist kein gültiges Kürzel (Kleinbuchstaben a-z, Ziffern, '_', höchstens 40 "
                            "Zeichen, z. B. vater oder sparkasse_giro)")
        cards = self.store.all()
        existing = next((c for c in cards if c.key == key), None)
        if existing is not None:
            raise CardError(f"die Karte {key!r} gibt es schon ({existing.path}) - ändern mit 'papierkram karten "
                            f"setzen {key} feld=wert'")
        raw = {"kuerzel": key, **{k: v for k, v in changes.items() if v is not None}}
        card = CardValidator(schema).card(raw, self.store.path_for(schema, key))
        self._check(card, cards)
        self.store.save(card)
        return card

    def update(self, name: str, changes: dict) -> tuple[Card, list[str]]:
        """(the written card, names of the fields whose value changed); nothing written when none changed"""
        cards = self.store.all()
        card = self.store.get(name)
        raw = dict(card.values)
        for field, value in changes.items():
            if value is None:
                raw.pop(field, None)
            else:
                raw[field] = value
        updated = CardValidator(card.schema).card(raw, card.path, card.comments)
        changed = [n for n in dict.fromkeys([*card.values, *updated.values])
                   if card.values.get(n) != updated.values.get(n)]
        if changed:
            self._check(updated, cards)
            self.store.save(updated)
        return updated, changed

    def holders_of(self, person: Card) -> list[Card]:
        """account cards naming the person as holder"""
        return [c for c in self.store.all() if c.kind == "konto" and person.key in (c.get("inhaber") or [])]

    def remove(self, card: Card) -> None:
        blocking = self.holders_of(card)
        if blocking:
            raise CardError(f"die Person {card.key!r} ist Inhaber von {', '.join(c.key for c in blocking)} - "
                            "erst dort 'inhaber' ändern")
        self.store.delete(card)

    def _check(self, card: Card, cards: list[Card]) -> None:
        others = [c for c in cards if c.key != card.key]
        CardStore.check_unique([*others, card])
        persons = {c.key for c in others if c.kind == "person"}
        unknown = [k for k in card.get("inhaber") or [] if k not in persons]
        if unknown:
            raise CardError(f"{card.path}, Feld 'inhaber': keine Personenkarte {', '.join(unknown)} - erst "
                            "'papierkram karten neu person <kuerzel> …' anlegen")
