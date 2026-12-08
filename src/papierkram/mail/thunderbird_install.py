"""Where thunderbird.exe lives, as the profile itself records it: compatibility.ini, written by Thunderbird at
every start, names the program directory (LastAppDir, else LastPlatformDir). Nothing is guessed: without the
file or the program there the caller gets a MailError naming what is missing."""
from __future__ import annotations

import configparser
from pathlib import Path

from .mail_error import MailError
from .thunderbird_profile import ThunderbirdProfile


class ThunderbirdInstall:
    PROGRAM = "thunderbird.exe"
    KEYS = ("LastAppDir", "LastPlatformDir")

    def __init__(self, profile: ThunderbirdProfile):
        self.profile = profile

    def executable(self) -> Path:
        ini_path = self.profile.path / "compatibility.ini"
        if not ini_path.is_file():
            raise MailError(f"{ini_path} fehlt - ich weiß nicht, wo {self.PROGRAM} liegt "
                            "(Thunderbird einmal mit diesem Profil starten)")
        ini = configparser.ConfigParser(interpolation=None, strict=False)
        ini.optionxform = str
        ini.read(ini_path, encoding="utf-8")
        section = ini["Compatibility"] if ini.has_section("Compatibility") else {}
        tried = []
        for key in self.KEYS:
            folder = section.get(key, "").strip()
            if folder:
                candidate = Path(folder) / self.PROGRAM
                if candidate.is_file():
                    return candidate
                tried.append(str(candidate))
        raise MailError(f"{ini_path}: kein {self.PROGRAM} gefunden"
                        + (f" (geprüft: {', '.join(tried)})" if tried else " (LastAppDir fehlt)"))
