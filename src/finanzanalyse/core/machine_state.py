"""state.toml in the data dir: what the program itself has to remember between runs, as one TOML
table per owner (e.g. [backup] cloud_id = "..."). settings.toml is Gunnar's file and is never
written by the program after the first init; machine-written values live here instead. Every
change is written atomically (AtomicWriter). The file is part of the backup (docs/backup.md)."""
from __future__ import annotations

import tomllib
from pathlib import Path

from .atomic_writer import AtomicWriter
from .errors import ConfigError
from .toml_writer import TomlWriter


class MachineState:
    HEADER = ("# Vom Programm geschrieben (docs/backup.md) - nicht von Hand ändern. Deine Einstellungen\n"
              "# stehen in settings.toml.\n")

    def __init__(self, path: Path | str):
        self.path = Path(path)

    def _load(self) -> dict:
        if not self.path.is_file():
            return {}
        try:
            with open(self.path, "rb") as f:
                data = tomllib.load(f)
        except tomllib.TOMLDecodeError as e:
            raise ConfigError(f"{self.path}: {e}") from e
        for owner, table in data.items():
            if not isinstance(table, dict):
                raise ConfigError(f"{self.path}: {owner} = ...: nur Tabellen ([{owner}]) erlaubt")
        return data

    def get(self, owner: str, key: str, default=None):
        return self._load().get(owner, {}).get(key, default)

    def table(self, owner: str) -> dict:
        return dict(self._load().get(owner, {}))

    def update(self, owner: str, **values) -> None:
        """set keys of the owner's table in one atomic write; a value of None removes the key"""
        data = self._load()
        table = data.setdefault(owner, {})
        for key, value in values.items():
            if value is None:
                table.pop(key, None)
            else:
                table[key] = value
        if not table:
            del data[owner]
        lines = [self.HEADER.rstrip("\n"), ""]
        for name in sorted(data):
            lines += TomlWriter.table(TomlWriter.key(name), data[name]) + [""]
        AtomicWriter(self.path).write_text("\n".join(lines))
