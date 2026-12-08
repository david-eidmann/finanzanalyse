"""A card file and back: reads the TOML (tomllib) with its comments and checks it (CardValidator); renders a
Card as TOML - a fixed first line, Gunnar's comments, the known fields in schema order, then the free extra
fields (tables last, as TOML requires)."""
from __future__ import annotations

import tomllib
from pathlib import Path

from ..core.errors import TomlValueError
from ..core.toml_comments import TomlComments
from ..core.toml_writer import TomlWriter
from .card import Card
from .card_error import CardError
from .card_schema import CardSchema
from .card_validator import CardValidator


class CardCodec:
    HEADER = "# Karte (papierkram karten, docs/karten.md) - nie in git; Gunnar darf sie im Editor ändern"

    @classmethod
    def read(cls, schema: CardSchema, path: Path) -> Card:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as e:
            raise CardError(f"{path}: keine UTF-8-Datei ({e})") from None
        try:
            raw = tomllib.loads(text)
        except tomllib.TOMLDecodeError as e:
            raise CardError(f"{path}: kein gültiges TOML ({e})") from None
        comments = tuple(c for c in TomlComments.of(text) if c != cls.HEADER)
        return CardValidator(schema).card(raw, path, comments)

    @classmethod
    def render(cls, card: Card) -> str:
        lines = [cls.HEADER, *card.comments]
        tables = []
        try:
            for name, value in {**card.known(), **card.extras()}.items():
                if isinstance(value, dict):
                    tables.append((name, value))
                else:
                    lines.append(f"{TomlWriter.key(name)} = {TomlWriter.value(value)}")
            for name, value in tables:
                lines += [""] + TomlWriter.table(TomlWriter.key(name), value)
        except TomlValueError as e:
            raise CardError(f"{card.path}: {e}") from None
        return "\n".join(lines) + "\n"
