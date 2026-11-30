"""Where the taxonomy and the rules lie: <repo>/regeln, or settings.toml [analysis] regeln = "<Pfad>"
(for tests and a second checkout). The files are committed; the database only holds their index."""
from __future__ import annotations

from pathlib import Path

from ..core.data_dir import DataDir
from .analysis_error import AnalysisError


class RulesRoot:
    DIR_NAME = "regeln"
    CATEGORIES_FILE = "kategorien.toml"
    RULES_FILE = "regeln.toml"
    SETTINGS_KEY = "regeln"

    def __init__(self, path: Path | str):
        self.path = Path(path)

    @classmethod
    def from_context(cls, ctx) -> "RulesRoot":
        # [analysis] is shared by the classes of the module; only this key is checked here
        value = ctx.config.section("analysis").get(cls.SETTINGS_KEY, "")
        if not isinstance(value, str):
            raise AnalysisError(f"settings.toml [analysis] regeln = {value!r}: Pfad als Text erwartet")
        if value.strip():
            path = Path(value.strip()).expanduser()
            if not path.is_absolute():
                raise AnalysisError(f"settings.toml [analysis] regeln = {value!r}: vollständiger Pfad erwartet")
            return cls(path)
        return cls(DataDir.repo_root() / cls.DIR_NAME)

    @property
    def categories_file(self) -> Path:
        return self.path / self.CATEGORIES_FILE

    @property
    def rules_file(self) -> Path:
        return self.path / self.RULES_FILE
