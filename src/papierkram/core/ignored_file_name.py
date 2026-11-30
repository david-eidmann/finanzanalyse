"""Names in a data folder that are never data: temp_* (the half-written files of AtomicWriter), dot
files and folders, and what Windows puts into folders (desktop.ini, Thumbs.db). One rule for the
document archive, its inbox and the cloud mirror of the archive."""
from __future__ import annotations

from .atomic_writer import AtomicWriter


class IgnoredFileName:
    SYSTEM_NAMES = frozenset({"desktop.ini", "thumbs.db"})   # compared case-insensitively

    @classmethod
    def is_ignored(cls, name: str) -> bool:
        return cls.is_temp(name) or name.startswith(".") or name.casefold() in cls.SYSTEM_NAMES

    @staticmethod
    def is_temp(name: str) -> bool:
        return name.startswith(AtomicWriter.PREFIX)
