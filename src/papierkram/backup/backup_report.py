"""What verify or restore did: German lines for Gunnar plus the problems found."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class BackupReport:
    lines: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    def note(self, text: str) -> None:
        self.lines.append(text)

    def problem(self, text: str) -> None:
        self.problems.append(text)
