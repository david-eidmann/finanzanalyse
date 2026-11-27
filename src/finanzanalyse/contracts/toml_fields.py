"""Typed access to one table of akte.toml; every problem becomes an AkteTomlError naming file and
key. An empty string means 'unknown' for every optional value (TOML has no null)."""
from __future__ import annotations

import datetime as dt
from pathlib import Path

from ..core.errors import MoneyParseError
from ..core.money import Money
from .akte_toml_error import AkteTomlError
from .period import Period


class TomlFields:
    def __init__(self, path: Path, table: dict, prefix: str = ""):
        self.path = path
        self.table = table
        self.prefix = prefix  # e.g. '[laufzeit] ' or '[[beitrag]] Nr. 2: '

    def error(self, key: str, problem: str) -> AkteTomlError:
        return AkteTomlError(self.path, f"{self.prefix}{key}", problem)

    def check_keys(self, allowed: set[str]) -> None:
        unknown = sorted(set(self.table) - allowed)
        if unknown:
            raise self.error(unknown[0], f"unbekannter Schlüssel (erlaubt: {', '.join(sorted(allowed))})")

    def text(self, key: str, required: bool = False) -> str | None:
        value = self.table.get(key, "")
        if not isinstance(value, str):
            raise self.error(key, f"Text in Anführungszeichen erwartet, steht da: {value!r}")
        value = value.strip()
        if not value:
            if required:
                raise self.error(key, "fehlt oder ist leer")
            return None
        return value

    def date(self, key: str, required: bool = False) -> dt.date | None:
        value = self.table.get(key, "")
        if isinstance(value, dt.datetime):
            raise self.error(key, f"nur ein Datum JJJJ-MM-TT, ohne Uhrzeit: {value!r}")
        if isinstance(value, dt.date):
            return value
        if isinstance(value, str) and not value.strip():
            if required:
                raise self.error(key, "Datum fehlt")
            return None
        if isinstance(value, str):
            try:
                return dt.date.fromisoformat(value.strip())
            except ValueError:
                pass
        raise self.error(key, f"Datum JJJJ-MM-TT erwartet, steht da: {value!r}")

    def period(self, key: str) -> Period | None:
        text = self.text(key)
        if text is None:
            return None
        try:
            return Period.parse(text)
        except ValueError as e:
            raise self.error(key, str(e)) from None

    def cents(self, key: str) -> int:
        value = self.table.get(key, "")
        if not isinstance(value, str) or not value.strip():
            raise self.error(key, f"Betrag als Text erwartet, z. B. \"1.234,56\", steht da: {value!r}")
        try:
            cents = Money.parse_cents(value)
        except MoneyParseError as e:
            raise self.error(key, str(e)) from None
        if cents <= 0:
            raise self.error(key, f"Betrag muss positiv sein: {value!r}")
        return cents

    def choice(self, key: str, convert, required: bool = False):
        """text converted by convert(text) (ValueError -> AkteTomlError); None when empty"""
        text = self.text(key, required)
        if text is None:
            return None
        try:
            return convert(text)
        except ValueError as e:
            raise self.error(key, str(e)) from None

    def subtable(self, key: str) -> "TomlFields":
        value = self.table.get(key, {})
        if not isinstance(value, dict):
            raise self.error(key, f"[{key}] muss eine Tabelle sein")
        return TomlFields(self.path, value, f"[{key}] ")

    def array_of_tables(self, key: str) -> list["TomlFields"]:
        value = self.table.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
            raise self.error(key, f"[[{key}]] muss eine Liste von Tabellen sein")
        return [TomlFields(self.path, v, f"[[{key}]] Nr. {i}: ") for i, v in enumerate(value, 1)]
