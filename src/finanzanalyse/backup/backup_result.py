"""Outcome of a backup run: one entry per target; a failing target does not stop the others."""
from __future__ import annotations

import datetime
from dataclasses import dataclass, field

from .target_result import TargetResult


@dataclass
class BackupResult:
    when: datetime.datetime
    targets: list[TargetResult] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.targets) and all(t.error is None for t in self.targets)

    @property
    def errors(self) -> list[TargetResult]:
        return [t for t in self.targets if t.error]

    @property
    def warnings(self) -> list[str]:
        return [f"{t.target}: {w}" for t in self.targets for w in t.warnings]

    def complaints(self) -> list[str]:
        """German lines for everything Gunnar has to know about: failed targets and warnings"""
        return [t.describe() for t in self.errors] + self.warnings
