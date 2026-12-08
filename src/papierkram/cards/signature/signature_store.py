"""Gunnar's signature images: daten/karten/unterschriften/<kuerzel>/<nr>.png (transparent background, cropped) plus
index.toml (SignatureIndex). Only the person card with rolle 'ich' may have signatures - the program never keeps or
sets in anybody else's signature. The folder lies inside daten/karten and so goes into the encrypted cloud backup
(mirrored tree 'karten')."""
from __future__ import annotations

import datetime
import logging
import os
import shutil
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from ...core.data_dir import DataDir
from ..card import Card
from .signature_error import SignatureError
from .signature_index import SignatureIndex
from .signature_variant import SignatureVariant

log = logging.getLogger("papierkram.cards.signature")


class SignatureStore:
    DIR_NAME = "unterschriften"
    OWN_ROLE = "ich"
    MAX_WIDTH = 1600            # pixels; a larger cut-out is scaled down when stored

    def __init__(self, cards_root: Path):
        self.root = Path(cards_root) / self.DIR_NAME

    @classmethod
    def of(cls, data_dir: DataDir) -> "SignatureStore":
        return cls(data_dir.cards)

    @classmethod
    def require_own(cls, card: Card) -> Card:
        if card.kind != "person" or (card.get("rolle") or "").casefold() != cls.OWN_ROLE:
            raise SignatureError(f"die Karte {card.key!r} ist nicht deine (rolle = ich) - Gunnar, das Programm "
                                 "verwahrt und setzt nur deine eigene Unterschrift, nie die einer anderen Person")
        return card

    def folder(self, key: str) -> Path:
        return self.root / key

    def variants(self, card: Card) -> list[SignatureVariant]:
        return SignatureIndex(self.folder(self.require_own(card).key)).read()

    def image_path(self, card: Card, variant: SignatureVariant) -> Path:
        return self.folder(card.key) / variant.file_name

    def get(self, card: Card, number: int) -> SignatureVariant:
        variants = self.variants(card)
        found = next((v for v in variants if v.number == number), None)
        if found is None:
            known = ", ".join(str(v.number) for v in variants) or "keine"
            raise SignatureError(f"keine Unterschrift Nr. {number} für {card.key} (vorhanden: {known})")
        return found

    def add(self, card: Card, image, pen: str, origin: str, unsure: bool = False,
            today: datetime.date | None = None) -> SignatureVariant:
        """stores the RGBA cut-out as the next number"""
        self.require_own(card)
        if pen not in SignatureVariant.PENS:
            raise SignatureError(f"Stift {pen!r} - erlaubt: {', '.join(SignatureVariant.PENS)}")
        if image.width > self.MAX_WIDTH:
            image = image.resize((self.MAX_WIDTH, max(1, round(image.height * self.MAX_WIDTH / image.width))))
        folder = self.folder(card.key)
        variants = SignatureIndex(folder).read()
        taken = [v.number for v in variants] + [int(p.stem) for p in folder.glob("*.png") if p.stem.isdigit()]
        variant = SignatureVariant(max(taken, default=0) + 1, pen, origin, image.width, image.height,
                                   today or datetime.date.today(), unsure)
        with AtomicWriter(folder / variant.file_name).temp_file() as tmp:
            image.save(tmp, format="PNG", optimize=True)
        SignatureIndex(folder).write([*variants, variant])
        log.info("signature %s/%d added (%s, %s)", card.key, variant.number, pen, origin)
        return variant

    def remove(self, card: Card, numbers: list[int] | None) -> list[SignatureVariant]:
        """removes the given numbers (None: all) and returns what went"""
        variants = self.variants(card)
        if numbers is not None:
            for number in numbers:
                self.get(card, number)
        gone = [v for v in variants if numbers is None or v.number in numbers]
        folder = self.folder(card.key)
        SignatureIndex(folder).write([v for v in variants if v not in gone])
        for variant in gone:
            (folder / variant.file_name).unlink(missing_ok=True)
        if numbers is None:
            shutil.rmtree(folder, ignore_errors=True)
        log.info("signatures of %s removed: %s", card.key, [v.number for v in gone])
        return gone

    def set_pen(self, card: Card, number: int, pen: str, sure: bool = False) -> SignatureVariant:
        """sets the pen; sure=True also clears the 'unsure' mark of a sheet import (Gunnar looked at it)"""
        if pen not in SignatureVariant.PENS:
            raise SignatureError(f"Stift {pen!r} - erlaubt: {', '.join(SignatureVariant.PENS)}")
        variants = self.variants(card)
        old = self.get(card, number)
        new = SignatureVariant(old.number, pen, old.origin, old.width, old.height, old.added, old.unsure and not sure)
        SignatureIndex(self.folder(card.key)).write([new if v.number == number else v for v in variants])
        return new

    def has_folder(self, key: str) -> bool:
        return self.folder(key).exists()

    def rename(self, old_key: str, new_key: str) -> bool:
        """moves the folder of a renamed card; False when there is none"""
        source, target = self.folder(old_key), self.folder(new_key)
        if not source.exists():
            return False
        if target.exists():
            raise SignatureError(f"{target} gibt es schon - der Unterschriften-Ordner von {old_key} kann nicht "
                                 "dorthin")
        os.replace(source, target)
        return True
