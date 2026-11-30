"""The quick inbox: one folder for everything Gunnar drops - scans, downloaded documents, bank exports
('papierkram eingang' sorts it, docs/architecture.md). Its sub-folder lokal/ (any depth) never reaches the API.

Where it is (settings.toml [eingang] ordner):
- set to a full path: that folder; set to "": no quick inbox;
- not set: <repo>/inbox - but only when the data directory is the default one, <repo>/daten. A data
  directory given with --data-dir or PAPIERKRAM_DATA_DIR (a test, a trial archive) has no quick inbox
  unless its settings name one, so nothing but Gunnar's own archive ever reads the repo's inbox/.

The folder must not contain the data directory and must not lie inside it (the data dir has its own
drop zones; a quick inbox around it would take the program's own files). Only the path is computed
here; nothing is read or created."""
from __future__ import annotations

import os
from pathlib import Path

from .data_dir import DataDir
from .errors import ConfigError, DataDirError


class QuickInbox:
    SECTION = "eingang"
    KEY = "ordner"
    DEFAULT_NAME = "inbox"
    LOCAL_NAME = "lokal"

    @classmethod
    def of(cls, data_dir: DataDir, config) -> Path | None:
        """the quick inbox of this data dir and its settings (Config), or None"""
        table = config.section(cls.SECTION)
        unknown = set(table) - {cls.KEY}
        if unknown:
            raise ConfigError(f"[{cls.SECTION}] unbekannte Schlüssel: {', '.join(sorted(unknown))}")
        if cls.KEY in table:
            value = table[cls.KEY]
            if not isinstance(value, str):
                raise ConfigError(f"[{cls.SECTION}] {cls.KEY} = {value!r}: Text erwartet")
            value = value.strip()
            if not value:
                return None
            folder = Path(os.path.expanduser(value))
            if not folder.is_absolute():
                raise ConfigError(f"[{cls.SECTION}] {cls.KEY} = {value!r}: vollständiger Pfad mit Laufwerk erwartet "
                                  "(ein relativer hinge vom Aufrufort ab)")
            return cls._checked(folder.resolve(), data_dir)
        return cls._default(data_dir)

    @classmethod
    def _default(cls, data_dir: DataDir) -> Path | None:
        try:
            repo = DataDir.repo_root()
        except DataDirError:
            return None
        if cls._key(data_dir.root) != cls._key((repo / DataDir.DEFAULT_NAME).resolve()):
            return None
        return cls._checked((repo / cls.DEFAULT_NAME).resolve(), data_dir)

    @classmethod
    def _checked(cls, folder: Path, data_dir: DataDir) -> Path:
        root = data_dir.root
        if cls._within(folder, root) or cls._within(root, folder):
            raise ConfigError(f"[{cls.SECTION}] {cls.KEY} = {str(folder)!r}: der Eingang darf das Datenverzeichnis "
                              f"{root} weder enthalten noch darin liegen")
        return folder

    @classmethod
    def local(cls, folder: Path) -> Path:
        return folder / cls.LOCAL_NAME

    @staticmethod
    def _key(path: Path) -> str:
        return os.path.normcase(os.path.abspath(path))

    @classmethod
    def _within(cls, path: Path, folder: Path) -> bool:
        p, f = cls._key(path), cls._key(folder)
        return p == f or p.startswith(f.rstrip(os.sep) + os.sep)
