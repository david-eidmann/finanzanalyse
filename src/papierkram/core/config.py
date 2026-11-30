"""Settings: daten/settings.toml <-> Config.

The core owns the [backup] section and parses it into typed fields. Every other top-level
table belongs to a module and is kept as a raw dict: a module reads it with
config.section("mail") and validates it itself, so adding module settings never needs an edit
here. The file belongs to Gunnar: to_toml()/save() only create the commented default template
on the first 'papierkram init' (save refuses to overwrite); nothing in the program rewrites it later.
What the program has to remember lives in state.toml (core/machine_state.py)."""
from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .atomic_writer import AtomicWriter
from .errors import ConfigError
from .toml_writer import TomlWriter

HEADER = """\
# Einstellungen von Papierkram (docs/architecture.md). 'papierkram' liest die Datei bei jedem Aufruf.
# Diese Datei gehört dir: das Programm legt sie nur beim ersten 'papierkram init' an und ändert sie nie
# wieder - eigene Kommentare und Einträge bleiben. Was das Programm sich merkt, steht in state.toml.
"""

BACKUP_COMMENT = """\
# Sicherung (docs/backup.md): 'papierkram backup run' legt einen Tagesstand der DB und dieser Datei
# unverschlüsselt in <Datenverzeichnis>\\backups ab und - wenn cloud_dir gesetzt ist - mit age
# verschlüsselt im Cloud-Ordner, dazu einmalig jede Rohdatei aus daten\\bank.
# Es bleiben die neuesten keep_days Tagesstände, von älteren Monaten je der neueste.
#   cloud_dir          z. B. "G:\\\\My Drive\\\\backups\\\\finanzanalyse"  ("" = keine Cloud-Sicherung)
#   keyring_service    Name des Eintrags in der Windows-Anmeldeinformationsverwaltung
#   auto_after_hours   nach einem Import wird gesichert, wenn die letzte Sicherung älter ist
"""

MODULE_COMMENT = """\
# Weitere Abschnitte gehören den Modulen und werden von ihnen geprüft, z. B.:
# [mail]
# thunderbird_profile = ""   # "" = automatisch über %APPDATA%\\Thunderbird\\profiles.ini
"""


@dataclass
class Config:
    backup_keep_days: int = 10
    backup_cloud_dir: str = ""
    backup_keyring_service: str = "finanzanalyse"   # früherer Produktname, bleibt für immer (docs/backup.md)
    backup_auto_after_hours: float = 6.0
    backup_legacy_cloud_id: str = ""  # [backup] cloud_id of an older settings.toml: read once into
    #                                   state.toml (backup/cloud_identity.py), then ignored
    sections: dict = field(default_factory=dict)  # module tables, raw

    CORE_SECTIONS = ("backup",)
    CLOUD_ID = re.compile(r"[0-9a-f]{32}")

    # --- reading -----------------------------------------------------------------------
    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        c = cls()
        b = data.get("backup", {})
        if not isinstance(b, dict):
            raise ConfigError("[backup] muss eine Tabelle sein")
        unknown = set(b) - {"keep_days", "cloud_dir", "keyring_service", "auto_after_hours", "cloud_id"}
        if unknown:
            raise ConfigError(f"[backup] unbekannte Schlüssel: {', '.join(sorted(unknown))}")
        keep = b.get("keep_days", c.backup_keep_days)
        if isinstance(keep, bool) or not isinstance(keep, int) or keep < 1:
            raise ConfigError(f"[backup] keep_days = {keep!r}: ganze Zahl >= 1 erwartet")
        c.backup_keep_days = keep
        c.backup_cloud_dir = cls._string(b, "cloud_dir", c.backup_cloud_dir)
        if c.backup_cloud_dir and not Path(c.backup_cloud_dir).is_absolute():
            raise ConfigError(f"[backup] cloud_dir = {c.backup_cloud_dir!r}: vollständiger Pfad mit "
                              "Laufwerk erwartet (ein relativer hinge vom Aufrufort ab)")
        c.backup_legacy_cloud_id = cls._string(b, "cloud_id", c.backup_legacy_cloud_id)
        if c.backup_legacy_cloud_id and not cls.CLOUD_ID.fullmatch(c.backup_legacy_cloud_id):
            raise ConfigError(f"[backup] cloud_id = {c.backup_legacy_cloud_id!r}: 32 Hex-Zeichen erwartet "
                              "(die Zeile wird nicht mehr gebraucht - löschen)")
        c.backup_keyring_service = cls._string(b, "keyring_service", c.backup_keyring_service)
        if not c.backup_keyring_service:
            raise ConfigError("[backup] keyring_service darf nicht leer sein")
        hours = b.get("auto_after_hours", c.backup_auto_after_hours)
        if isinstance(hours, bool) or not isinstance(hours, (int, float)) or hours < 0:
            raise ConfigError(f"[backup] auto_after_hours = {hours!r}: Zahl >= 0 erwartet")
        c.backup_auto_after_hours = float(hours)
        for name, value in data.items():
            if name in cls.CORE_SECTIONS:
                continue
            if not isinstance(value, dict):
                raise ConfigError(f"{name} = ...: auf oberster Ebene sind nur Tabellen ([{name}]) erlaubt")
            c.sections[name] = value
        return c

    @classmethod
    def load(cls, path: Path) -> "Config":
        path = Path(path)
        if not path.is_file():
            raise ConfigError(f"{path} fehlt - zuerst 'papierkram init' ausführen")
        try:
            with open(path, "rb") as f:
                data = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise ConfigError(f"{path}: {e}") from e
        return cls.from_dict(data)

    @classmethod
    def load_or_create(cls, path: Path) -> "Config":
        """parse the settings file, writing the default template first if it does not exist (the
        only moment the program writes it)"""
        path = Path(path)
        if not path.exists():
            cls().save(path)
        return cls.load(path)

    def section(self, name: str) -> dict:
        """a module's raw settings table ({} when absent)"""
        if name in self.CORE_SECTIONS:
            raise ConfigError(f"[{name}] gehört dem Kern und ist über die Felder von Config erreichbar")
        return self.sections.get(name, {})

    @staticmethod
    def absolute_cloud_dir(value: str) -> str:
        """a cloud folder from the command line, made absolute ('' = no cloud backup)"""
        value = value.strip()
        return os.path.abspath(os.path.expanduser(value)) if value else ""

    def set_cloud_dir(self, value: str) -> None:
        """in memory only (a new settings.toml template, the inventory of 'papierkram init')"""
        self.backup_cloud_dir = self.absolute_cloud_dir(value)

    # --- writing -----------------------------------------------------------------------
    def to_toml(self) -> str:
        out = [HEADER, BACKUP_COMMENT.rstrip("\n"), "[backup]",
               f"keep_days = {self.backup_keep_days}",
               f"cloud_dir = {TomlWriter.value(self.backup_cloud_dir)}",
               f"keyring_service = {TomlWriter.value(self.backup_keyring_service)}",
               f"auto_after_hours = {TomlWriter.value(self.backup_auto_after_hours)}",
               ""]
        if self.sections:
            for name, data in self.sections.items():
                out += TomlWriter.table(TomlWriter.key(name), data) + [""]
        else:
            out.append(MODULE_COMMENT.rstrip("\n"))
        return "\n".join(out) + "\n"

    def save(self, path: Path) -> Path:
        """create the settings file from the template; an existing one is never overwritten"""
        path = Path(path)
        if path.exists():
            raise ConfigError(f"{path} gibt es schon - das Programm schreibt diese Datei nicht um "
                              "(Änderungen von Hand)")
        return AtomicWriter(path).write_text(self.to_toml())

    @staticmethod
    def _string(table: dict, key: str, default: str) -> str:
        v = table.get(key, default)
        if not isinstance(v, str):
            raise ConfigError(f"[backup] {key} = {v!r}: Text erwartet")
        return v.strip()
