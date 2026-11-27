"""An akte.toml that cannot be read or violates the format of docs/akten.md."""
from __future__ import annotations

from pathlib import Path

from ..core.errors import FinanzError


class AkteTomlError(FinanzError):
    """message: '<file> [<table>] <key>: <problem>' so Gunnar finds the line at once"""

    def __init__(self, path: Path | str, key: str, problem: str):
        self.path = Path(path)
        self.key = key.strip().rstrip(":")
        self.problem = problem
        where = f" {self.key}" if self.key else ""
        super().__init__(f"{self.path}{where}: {problem}")
