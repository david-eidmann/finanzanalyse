"""One registry entry: the words that call it, the class as 'module:Class' and a help line."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CommandSpec:
    path: str        # 'backup run' - words separated by single spaces
    target: str      # 'finanzanalyse.backup.commands.backup_run_command:BackupRunCommand'
    help: str        # one German line for the overview
    origin: str = "core"             # 'core' (cli/command_table.py) or the module whose manifest named it
    package: str = "finanzanalyse"   # top-level package of that module

    @property
    def words(self) -> tuple[str, ...]:
        return tuple(self.path.split())

    @property
    def module(self) -> str:
        return self.target.partition(":")[0]

    @property
    def class_name(self) -> str:
        return self.target.partition(":")[2]
