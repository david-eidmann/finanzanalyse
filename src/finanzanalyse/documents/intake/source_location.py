"""Where a source lies, judged on the resolved path (any depth, Windows case-insensitive) - never on
the name or the way it was given (relative, '..', other case):
- below daten/inbox/dokumente/lokal/ (at any depth): it never reaches the API;
- below daten/dokumente/ (the archive): it is never taken in again, and never removed.

The one place these two rules live: SourceCollector routes with it, and the intake checks it once
more right before the transcriber is chosen (Intake.transcriber_for), so no caller can bypass it."""
from __future__ import annotations

import os
from pathlib import Path

from ...core.data_dir import DataDir


class SourceLocation:
    def __init__(self, data_dir: DataDir):
        self.data_dir = data_dir

    def in_local_zone(self, path: Path) -> bool:
        return self._below(path, self.data_dir.documents_inbox_local)

    def in_archive(self, path: Path) -> bool:
        return self._below(path, self.data_dir.documents)

    def is_zone_child(self, path: Path) -> bool:
        """a file directly in the drop zone or directly in lokal/"""
        parent = self._key(Path(path).resolve().parent)
        return parent in (self._key(self.data_dir.documents_inbox), self._key(self.data_dir.documents_inbox_local))

    @classmethod
    def _below(cls, path: Path, folder: Path) -> bool:
        inner, outer = cls._key(path), cls._key(folder)
        return inner != outer and inner.startswith(outer.rstrip(os.sep) + os.sep)

    @staticmethod
    def _key(path: Path) -> str:
        return os.path.normcase(str(Path(path).resolve()))
