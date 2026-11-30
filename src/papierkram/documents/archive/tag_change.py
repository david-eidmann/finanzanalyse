"""What a tag operation changed: per document the tags written, and those that needed no change."""
from __future__ import annotations

from dataclasses import dataclass, field

from .archive_problem import ArchiveProblem


@dataclass
class TagChange:
    changed: list[str] = field(default_factory=list)       # tags added / removed, or paths rewritten
    unchanged: list[str] = field(default_factory=list)     # already there / not there
    skipped: list[ArchiveProblem] = field(default_factory=list)   # unreadable sidecars, never rewritten
    display: str = ""                                       # the display form written (rename)
