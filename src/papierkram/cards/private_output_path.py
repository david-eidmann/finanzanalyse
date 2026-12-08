"""Where a file with personal data may be written by the cards module (a filled form, an overview of signatures):
not the source itself, not below the data directory (the program's own files live there) and not in a place of the
repo git tracks - inside the repo only where 'git check-ignore' confirms the path is ignored. An existing file is
replaced only when the caller allows it."""
from __future__ import annotations

import subprocess
from pathlib import Path

from ..core.data_dir import DataDir
from .card_error import CardError


class PrivateOutputPath:
    def __init__(self, data_dir: DataDir, repo_root: Path | None = None):
        self.data_dir = data_dir
        self.repo_root = Path(repo_root) if repo_root else DataDir.repo_root()

    def check(self, target: Path | str, source: Path | None = None, replace: bool = False,
              suffix: str | None = None, option: str = "--nach") -> Path:
        target = Path(target).expanduser().resolve()
        if suffix and target.suffix.lower() != suffix:
            raise CardError(f"{option} {target}: erwartet eine Datei *{suffix}")
        if source is not None and target == Path(source).resolve():
            raise CardError(f"{option} {target}: das ist die Quelle selbst - das Original wird nie verändert")
        if target.is_relative_to(self.data_dir.root):
            raise CardError(f"{option} {target}: liegt im Datenverzeichnis {self.data_dir.root} - dort schreibt nur "
                            "das Programm seine eigenen Dateien; bitte einen Ordner außerhalb wählen (z. B. Downloads)")
        if target.is_relative_to(self.repo_root.resolve()) and not self._ignored(target):
            raise CardError(f"{option} {target}: liegt in einem von git verfolgten Teil des Repos - die Datei enthält "
                            "persönliche Daten; bitte einen Ordner außerhalb des Repos wählen")
        if target.exists() and not replace:
            raise CardError(f"{option} {target}: die Datei gibt es schon - ersetzen mit --ersetzen")
        if not target.parent.is_dir():
            raise CardError(f"{option} {target}: den Ordner {target.parent} gibt es nicht")
        return target

    def _ignored(self, target: Path) -> bool:
        try:
            done = subprocess.run(["git", "-C", str(self.repo_root), "check-ignore", "-q", "--", str(target)],
                                  capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return False
        return done.returncode == 0
