"""The [mail] table of settings.toml, validated.

[mail]
thunderbird_profile = ""   # "" = default profile from %APPDATA%\\Thunderbird\\profiles.ini
finance_rules = ""         # "" = the rule file shipped with the module (finance_rules.toml)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .mail_error import MailError


@dataclass(frozen=True)
class MailSettings:
    thunderbird_profile: Path | None = None
    finance_rules: Path | None = None

    KEYS = ("thunderbird_profile", "finance_rules")

    @classmethod
    def from_section(cls, section: dict) -> "MailSettings":
        unknown = set(section) - set(cls.KEYS)
        if unknown:
            raise MailError(f"[mail] unbekannte Schlüssel: {', '.join(sorted(unknown))} "
                            f"(erlaubt: {', '.join(cls.KEYS)})")
        values = {}
        for key in cls.KEYS:
            value = section.get(key, "")
            if not isinstance(value, str):
                raise MailError(f"[mail] {key} = {value!r}: Text (Pfad) erwartet")
            values[key] = Path(value.strip()).expanduser() if value.strip() else None
        return cls(**values)
