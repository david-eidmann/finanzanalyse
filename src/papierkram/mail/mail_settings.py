"""The [mail] table of settings.toml, validated.

[mail]
thunderbird_profile = ""   # "" = default profile from %APPDATA%\\Thunderbird\\profiles.ini
finance_rules = ""         # "" = the rule file shipped with the module (finance_rules.toml)
old_draft_days = 60        # drafts in a drafts folder older than this are shown after 'mail entwurf speichern|liste'
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .mail_error import MailError


@dataclass(frozen=True)
class MailSettings:
    thunderbird_profile: Path | None = None
    finance_rules: Path | None = None
    old_draft_days: int = 60

    PATH_KEYS = ("thunderbird_profile", "finance_rules")
    KEYS = (*PATH_KEYS, "old_draft_days")

    @classmethod
    def from_section(cls, section: dict) -> "MailSettings":
        unknown = set(section) - set(cls.KEYS)
        if unknown:
            raise MailError(f"[mail] unbekannte Schlüssel: {', '.join(sorted(unknown))} "
                            f"(erlaubt: {', '.join(cls.KEYS)})")
        values: dict = {}
        for key in cls.PATH_KEYS:
            value = section.get(key, "")
            if not isinstance(value, str):
                raise MailError(f"[mail] {key} = {value!r}: Text (Pfad) erwartet")
            values[key] = Path(value.strip()).expanduser() if value.strip() else None
        days = section.get("old_draft_days", cls.old_draft_days)
        if isinstance(days, bool) or not isinstance(days, int) or days < 1:
            raise MailError(f"[mail] old_draft_days = {days!r}: ganze Zahl >= 1 erwartet")
        values["old_draft_days"] = days
        return cls(**values)
