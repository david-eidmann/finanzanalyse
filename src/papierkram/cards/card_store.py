"""The card files below daten/karten: personen/<kuerzel>.toml and konten/<kuerzel>.toml. The files are the
truth; every read checks every card again (Gunnar may have edited one), and the set as a whole: a kuerzel names
one card only (person and account share one name space) and an IBAN belongs to one account card only.
Written only through AtomicWriter."""
from __future__ import annotations

import logging
from pathlib import Path

from ..core.atomic_writer import AtomicWriter
from ..core.data_dir import DataDir
from ..core.ignored_file_name import IgnoredFileName
from .card import Card
from .card_codec import CardCodec
from .card_error import CardError
from .card_schema import CardSchema

log = logging.getLogger("papierkram.cards")


class CardStore:
    SUFFIX = ".toml"

    def __init__(self, root: Path):
        self.root = Path(root)

    @classmethod
    def of(cls, data_dir: DataDir) -> "CardStore":
        return cls(data_dir.cards)

    def path_for(self, schema: CardSchema, key: str) -> Path:
        return self.root / schema.folder / f"{key}{self.SUFFIX}"

    def all(self) -> list[Card]:
        """every card, persons first, each kind by kuerzel; raises CardError on the first faulty file"""
        cards: list[Card] = []
        for schema in CardSchema.all():
            folder = self.root / schema.folder
            if not folder.is_dir():
                continue
            for path in sorted(folder.iterdir()):
                if path.suffix.lower() != self.SUFFIX or not path.is_file() or IgnoredFileName.is_ignored(path.name):
                    continue
                cards.append(CardCodec.read(schema, path))
        self.check_unique(cards)
        return cards

    def find(self, key: str) -> Card | None:
        return next((c for c in self.all() if c.key == key), None)

    def get(self, name: str) -> Card:
        """the card of a kuerzel, or the only person card with that rolle ('vater')"""
        cards = self.all()
        found = next((c for c in cards if c.key == name), None)
        if found is not None:
            return found
        by_role = [c for c in cards if c.kind == "person" and (c.get("rolle") or "").casefold() == name.casefold()]
        if len(by_role) == 1:
            return by_role[0]
        if by_role:
            raise CardError(f"Rolle {name!r} haben mehrere Karten ({', '.join(c.key for c in by_role)}) "
                            "- bitte das Kürzel angeben")
        raise CardError(f"keine Karte {name!r} - Gunnar, 'papierkram karten liste' zeigt alle Kürzel")

    def save(self, card: Card) -> Path:
        AtomicWriter(card.path).write_text(CardCodec.render(card))
        log.info("card %s written: %s", card.key, card.path)
        return card.path

    def delete(self, card: Card) -> None:
        card.path.unlink()
        log.info("card %s removed: %s", card.key, card.path)

    @staticmethod
    def check_unique(cards: list[Card]) -> None:
        """a kuerzel names one card, an IBAN (current or former) belongs to one card"""
        keys: dict[str, Card] = {}
        ibans: dict[str, Card] = {}
        for card in cards:
            other = keys.setdefault(card.key, card)
            if other is not card:
                raise CardError(f"Kürzel {card.key!r} gibt es zweimal: {other.path} und {card.path} "
                                "- eine der Dateien umbenennen")
            for iban in card.ibans():
                owner = ibans.setdefault(iban, card)
                if owner is not card:
                    raise CardError(f"IBAN {iban} steht auf zwei Karten: {owner.path} und {card.path}")
