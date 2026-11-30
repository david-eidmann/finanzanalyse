"""Where the akten/ tree lies: <repo>/akten, or settings.toml [akten] verzeichnis = "<Pfad>"
(for tests and a second checkout). The tree is committed; the data dir only holds its index.
docs_dir()/unsorted_dir are the former document folders (legacy, read by the takeover into the
archive until they are removed from git)."""
from __future__ import annotations

from pathlib import Path

from ..contracts.akte_layout import AkteLayout
from ..core.data_dir import DataDir
from .documents_error import DocumentsError


class AktenRoot:
    SETTINGS_KEYS = {"verzeichnis"}

    def __init__(self, path: Path | str):
        self.path = Path(path)

    @classmethod
    def from_context(cls, ctx) -> "AktenRoot":
        return cls.from_config(ctx.config)

    @classmethod
    def from_config(cls, config) -> "AktenRoot":
        section = config.section("akten")
        unknown = set(section) - cls.SETTINGS_KEYS
        if unknown:
            raise DocumentsError(f"settings.toml [akten]: unbekannte Schlüssel {', '.join(sorted(unknown))} "
                                 f"(erlaubt: verzeichnis)")
        value = section.get("verzeichnis", "")
        if not isinstance(value, str):
            raise DocumentsError(f"settings.toml [akten] verzeichnis = {value!r}: Pfad als Text erwartet")
        if value.strip():
            path = Path(value.strip()).expanduser()
            if not path.is_absolute():
                raise DocumentsError(f"settings.toml [akten] verzeichnis = {value!r}: vollständiger Pfad erwartet")
            return cls(path)
        return cls(DataDir.repo_root() / AkteLayout.INDEX_PREFIX)

    def require(self) -> "AktenRoot":
        if not self.path.is_dir():
            raise DocumentsError(f"Aktenordner {self.path} fehlt - 'papierkram akten new <bereich>/<akte>' legt ihn an")
        return self

    def akte_dir(self, akte_key: str) -> Path:
        return self.path / Path(*akte_key.split("/"))

    def docs_dir(self, akte_key: str) -> Path:
        return self.akte_dir(akte_key) / AkteLayout.DOCS_DIR

    @property
    def unsorted_dir(self) -> Path:
        return self.path / AkteLayout.UNSORTED

    def index_path(self, file: Path) -> str:
        """'akten/<rel>' with '/', the key of the document index"""
        return f"{AkteLayout.INDEX_PREFIX}/{file.relative_to(self.path).as_posix()}"
