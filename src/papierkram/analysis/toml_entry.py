"""Typed, strict access to one [[table]] entry of a hand-edited TOML file of regeln/: every problem is an
AnalysisError naming file, entry and key; an empty string counts as 'not given'."""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

from .analysis_error import AnalysisError


class TomlEntry:
    def __init__(self, path: Path, label: str, table):
        self.path = path
        self.label = label        # e.g. "[[regel]] Nr. 4 'Kfz-Versicherung'"
        if not isinstance(table, dict):
            raise self.error("", "muss eine Tabelle sein")
        self.table = table

    @staticmethod
    def load(path: Path) -> dict:
        """the parsed file; missing, undecodable or invalid TOML is an AnalysisError naming the file"""
        if not path.is_file():
            raise AnalysisError(f"{path}: Datei fehlt")
        try:
            return tomllib.loads(path.read_bytes().decode("utf-8-sig"))
        except UnicodeDecodeError as e:
            raise AnalysisError(f"{path}: keine UTF-8-Datei ({e.reason} an Byte {e.start})") from None
        except tomllib.TOMLDecodeError as e:
            raise AnalysisError(f"{path}: kein gültiges TOML: {e}") from None

    def error(self, key: str, problem: str) -> AnalysisError:
        where = f"{self.path}: {self.label}" + (f", Schlüssel '{key}'" if key else "")
        return AnalysisError(f"{where}: {problem}")

    def check_keys(self, allowed: tuple[str, ...]) -> None:
        unknown = sorted(set(self.table) - set(allowed))
        if unknown:
            raise self.error(unknown[0], f"unbekannter Schlüssel (erlaubt: {', '.join(allowed)})")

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

    def choice(self, key: str, mapping: dict[str, str]) -> str | None:
        """the mapped value of a text that must be one of mapping's keys"""
        text = self.text(key)
        if text is None:
            return None
        if text.lower() not in mapping:
            raise self.error(key, f"unbekannter Wert {text!r} (erlaubt: {', '.join(mapping)})")
        return mapping[text.lower()]

    def pattern(self, key: str) -> str | None:
        text = self.text(key)
        if text is not None:
            try:
                re.compile(text, re.IGNORECASE)
            except re.error as e:
                raise self.error(key, f"kein gültiger regulärer Ausdruck: {e}") from None
        return text

    def flag(self, key: str) -> bool | None:
        value = self.table.get(key)
        if value is not None and not isinstance(value, bool):
            raise self.error(key, f"true oder false erwartet, steht da: {value!r}")
        return value
