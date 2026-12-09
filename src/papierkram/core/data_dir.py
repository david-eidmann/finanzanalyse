"""The data directory: the one place for every path of the gitignored data (docs/architecture.md).

Resolution order: --data-dir, then the environment variable PAPIERKRAM_DATA_DIR (or, when that is
not set, the former FINANZ_DATA_DIR), then
<repo>/daten, where <repo> is the directory holding this package's pyproject.toml."""
from __future__ import annotations

import os
from pathlib import Path

from .errors import DataDirError


class DataDir:
    ENV_VAR = "PAPIERKRAM_DATA_DIR"
    LEGACY_ENV_VAR = "FINANZ_DATA_DIR"   # former name, read only when ENV_VAR is not set
    DEFAULT_NAME = "daten"
    SUBDIRS = ("inbox", "bank", "backups", "dokumente")

    def __init__(self, root: Path | str):
        self.root = Path(root).expanduser().resolve()

    @classmethod
    def resolve(cls, cli_value: str | Path | None = None) -> "DataDir":
        if cli_value:
            return cls(cli_value)
        env = os.environ.get(cls.ENV_VAR, "").strip() or os.environ.get(cls.LEGACY_ENV_VAR, "").strip()
        if env:
            return cls(env)
        return cls(cls.repo_root() / cls.DEFAULT_NAME)

    @staticmethod
    def repo_root(start: Path | None = None) -> Path:
        """the repo checkout this package runs from: the nearest parent with a pyproject.toml
        that declares the project 'papierkram'"""
        here = Path(start or __file__).resolve()
        for parent in [here, *here.parents]:
            candidate = parent / "pyproject.toml"
            if candidate.is_file() and 'name = "papierkram"' in candidate.read_text(encoding="utf-8"):
                return parent
        raise DataDirError(f"Kein Repo (pyproject.toml von papierkram) oberhalb von {here} gefunden "
                           f"- bitte --data-dir oder {DataDir.ENV_VAR} angeben")

    # --- paths -------------------------------------------------------------------------
    @property
    def db_path(self) -> Path:
        return self.root / "finanz.db"

    @property
    def mail_index_path(self) -> Path:
        """the mail index: a cache, rebuildable, not backed up"""
        return self.root / "mail_index.db"

    @property
    def settings_path(self) -> Path:
        return self.root / "settings.toml"

    @property
    def state_path(self) -> Path:
        """state.toml: what the program itself remembers (docs/backup.md); settings.toml is Gunnar's
        and never written by the program after the first init"""
        return self.root / "state.toml"

    @property
    def log_path(self) -> Path:
        return self.root / "papierkram.log"

    @property
    def inbox(self) -> Path:
        return self.root / "inbox"

    @property
    def bank(self) -> Path:
        """raw bank files, daten/bank/<bank>/<konto>/<file>, unchanged (owned by banking)"""
        return self.root / "bank"

    @property
    def documents(self) -> Path:
        """the document archive, daten/dokumente/<jahr>/<original> + <sidecar>.md (owned by documents)"""
        return self.root / "dokumente"

    @property
    def cards(self) -> Path:
        """the cards of persons and accounts, daten/karten/{personen,konten}/<kuerzel>.toml (owned by cards,
        docs/karten.md); created on the first card, not by create()"""
        return self.root / "karten"

    @property
    def mail_drafts(self) -> Path:
        """the drafts book of 'papierkram mail entwurf', daten/mail_entwuerfe/ (buch.json, texte/; owned by mail,
        docs/mail.md); created with the first draft, not by create()"""
        return self.root / "mail_entwuerfe"

    @property
    def documents_inbox(self) -> Path:
        """drop zone of the document archive; its sub-folder 'lokal' is never sent to the API. The
        bank import only takes files lying directly in inbox/, so the two never fight over a file.
        Created by the documents intake on its first run, not by create()."""
        return self.inbox / "dokumente"

    @property
    def documents_inbox_local(self) -> Path:
        return self.documents_inbox / "lokal"

    @property
    def backups(self) -> Path:
        return self.root / "backups"

    # --- state -------------------------------------------------------------------------
    def create(self) -> None:
        """create the directory and its subdirectories (idempotent)"""
        self.root.mkdir(parents=True, exist_ok=True)
        for name in self.SUBDIRS:
            (self.root / name).mkdir(exist_ok=True)

    def is_initialized(self) -> bool:
        return self.settings_path.is_file() and self.db_path.is_file()

    def require_initialized(self) -> None:
        if not self.is_initialized():
            raise DataDirError(f"Das Datenverzeichnis {self.root} ist noch nicht angelegt "
                               "- zuerst 'papierkram init' ausführen")

    def __repr__(self) -> str:
        return f"DataDir({str(self.root)!r})"
