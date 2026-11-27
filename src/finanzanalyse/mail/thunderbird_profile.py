"""A Thunderbird profile directory: where it is and which mbox files it holds.

Discovery: an explicit path (settings [mail] thunderbird_profile) wins; else profiles.ini in
%APPDATA%\\Thunderbird: the profile an [Install...] section names as Default (what Thunderbird
actually starts), then a [Profile...] with Default=1, then the only profile.

Accounts come from prefs.js (mail.server.serverN.directory / directory-rel); folders below
ImapMail/ and Mail/ that prefs.js does not name are found too. An mbox file is a regular file
that either has a sibling '<name>.msf' (Thunderbird's summary) or no extension. Nothing in the
profile is ever written."""
from __future__ import annotations

import configparser
import logging
import os
import re
from pathlib import Path

from .mail_error import MailError
from .mailbox_file import MailboxFile

log = logging.getLogger("finanzanalyse.mail.profile")


class ThunderbirdProfile:
    PREF_DIR = re.compile(r'user_pref\("mail\.server\.(server\d+)\.(directory|directory-rel)",\s*"(.*)"\);')
    STORE_ROOTS = ("ImapMail", "Mail")
    # files without extension in an account dir that are not mailboxes
    NOT_MBOX = {"msgFilterRules", "filterlog", "popstate"}

    def __init__(self, path: Path | str):
        self.path = Path(path)
        if not self.path.is_dir():
            raise MailError(f"Thunderbird-Profil {self.path} existiert nicht")

    # --- discovery ---------------------------------------------------------------------
    @classmethod
    def locate(cls, configured: Path | None = None, appdata: Path | str | None = None) -> "ThunderbirdProfile":
        if configured is not None:
            return cls(configured)
        base = Path(appdata or os.environ.get("APPDATA", "")) / "Thunderbird"
        ini_path = base / "profiles.ini"
        if not ini_path.is_file():
            raise MailError(f"Kein Thunderbird gefunden ({ini_path} fehlt) - Profil in settings.toml "
                            "unter [mail] thunderbird_profile eintragen")
        ini = configparser.ConfigParser(interpolation=None, strict=False)
        ini.optionxform = str
        ini.read(ini_path, encoding="utf-8")
        chosen = cls._choose(ini)
        if chosen is None:
            raise MailError(f"{ini_path}: kein Standardprofil erkennbar - Profil in settings.toml "
                            "unter [mail] thunderbird_profile eintragen")
        relative, path = chosen
        return cls(base / path if relative else Path(path))

    @staticmethod
    def _choose(ini: configparser.ConfigParser) -> tuple[bool, str] | None:
        installs = [s for s in ini.sections() if s.startswith("Install") and ini[s].get("Default")]
        if installs:
            return True, ini[installs[0]]["Default"]  # Install defaults are always relative
        profiles = [ini[s] for s in ini.sections() if s.startswith("Profile") and s[7:].isdigit()]
        defaults = [p for p in profiles if p.get("Default") == "1"] or (profiles if len(profiles) == 1 else [])
        if not defaults:
            return None
        p = defaults[0]
        return p.get("IsRelative", "1") == "1", p["Path"]

    # --- contents ----------------------------------------------------------------------
    def account_dirs(self) -> list[Path]:
        """account directories: from prefs.js, plus any directory below ImapMail/ and Mail/"""
        dirs: dict[str, Path] = {}
        prefs = self.path / "prefs.js"
        if prefs.is_file():
            for match in self.PREF_DIR.finditer(prefs.read_text(encoding="utf-8", errors="replace")):
                _, kind, value = match.groups()
                value = value.replace("\\\\", "\\")
                if kind == "directory-rel":
                    if not value.startswith("[ProfD]"):
                        continue
                    candidate = self.path / value[len("[ProfD]"):]
                else:
                    candidate = Path(value)
                if candidate.is_dir():
                    dirs[os.path.normcase(str(candidate.resolve()))] = candidate
        for root in self.STORE_ROOTS:
            store = self.path / root
            if store.is_dir():
                for child in store.iterdir():
                    if child.is_dir():
                        dirs.setdefault(os.path.normcase(str(child.resolve())), child)
        return sorted(dirs.values(), key=lambda p: str(p).lower())

    def mailbox_files(self) -> list[MailboxFile]:
        result: list[MailboxFile] = []
        for account_dir in self.account_dirs():
            account = account_dir.name
            for dirpath, _dirnames, filenames in os.walk(account_dir):
                names = set(filenames)
                for name in filenames:
                    if not self._is_mbox(name, names):
                        continue
                    path = Path(dirpath) / name
                    rel_parts = path.relative_to(account_dir).parts
                    folder = "/".join(p[:-4] if p.endswith(".sbd") else p for p in rel_parts)
                    result.append(MailboxFile(account, folder, path))
        log.info("profile %s: %d mbox files", self.path, len(result))
        return sorted(result, key=lambda m: m.key.lower())

    def _is_mbox(self, name: str, siblings: set[str]) -> bool:
        if name.endswith(".msf") or name in self.NOT_MBOX:
            return False
        return f"{name}.msf" in siblings or "." not in name

    def __repr__(self) -> str:
        return f"ThunderbirdProfile({str(self.path)!r})"
