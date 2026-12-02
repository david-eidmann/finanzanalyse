"""settings.toml [scan] - all keys optional, defaults here (only Gunnar edits the file):

    muster = ["Scan*.pdf"]            file names of scanner feeds (fnmatch, case-insensitive)
    trenner = "danach"                a separator slip names the pile BEFORE it ("danach") or after it ("davor")
    pruef_modell = "claude-haiku-5-5" cheap check of probably empty pages
    lese_modell = "claude-opus-5-5"   reader (one call per page)
    ordnungs_modell = "claude-opus-5-5"  grouping (text only)
    klaer_modell = "claude-opus-5-5" second opinion / unclear cases (with images)
    kante = 2200                      long edge in px of the image sent

An unknown key or a value of the wrong type is a ConfigError naming the key."""
from __future__ import annotations

import fnmatch
from dataclasses import dataclass

from ...core.errors import ConfigError


@dataclass(frozen=True)
class ScanSettings:
    SECTION = "scan"
    AFTER, BEFORE = "danach", "davor"

    patterns: tuple[str, ...] = ("Scan*.pdf",)
    separator_side: str = AFTER
    check_model: str = "claude-haiku-5-5"
    read_model: str = "claude-opus-5-5"
    group_model: str = "claude-opus-5-5"
    clarify_model: str = "claude-opus-5-5"
    edge: int = 2200

    _KEYS = {"muster": "patterns", "trenner": "separator_side", "pruef_modell": "check_model",
             "lese_modell": "read_model", "ordnungs_modell": "group_model", "klaer_modell": "clarify_model",
             "kante": "edge"}

    @classmethod
    def from_config(cls, config) -> "ScanSettings":
        return cls.from_section(config.section(cls.SECTION))

    @classmethod
    def from_section(cls, table: dict) -> "ScanSettings":
        where = f"settings.toml [{cls.SECTION}]"
        unknown = sorted(set(table) - set(cls._KEYS))
        if unknown:
            raise ConfigError(f"{where}: unbekannte Schlüssel {', '.join(unknown)} "
                              f"(erlaubt: {', '.join(cls._KEYS)})")
        values = {}
        for key, value in table.items():
            if key == "muster":
                if not isinstance(value, list) or not value or not all(isinstance(p, str) and p.strip() for p in value):
                    raise ConfigError(f'{where} muster = {value!r}: Liste von Mustern erwartet, z. B. ["Scan*.pdf"]')
                value = tuple(p.strip() for p in value)
            elif key == "kante":
                if isinstance(value, bool) or not isinstance(value, int) or not 500 <= value <= 8000:
                    raise ConfigError(f"{where} kante = {value!r}: ganze Zahl von 500 bis 8000 (Pixel) erwartet")
            elif key == "trenner":
                if value not in (cls.AFTER, cls.BEFORE):
                    raise ConfigError(f'{where} trenner = {value!r}: "{cls.AFTER}" oder "{cls.BEFORE}" erwartet')
            elif not isinstance(value, str) or not value.strip():
                raise ConfigError(f'{where} {key} = {value!r}: Modell-ID als Text erwartet, z. B. "claude-opus-5-5"')
            else:
                value = value.strip()
            values[cls._KEYS[key]] = value
        return cls(**values)

    def matches(self, name: str) -> bool:
        """the file name matches one of the patterns (case-insensitive)"""
        folded = name.casefold()
        return any(fnmatch.fnmatchcase(folded, p.casefold()) for p in self.patterns)
