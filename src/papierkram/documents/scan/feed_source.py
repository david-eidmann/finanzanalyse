"""One scanner feed found by FeedCollector: where it lies, whether it leaves its place after the ingest
(only a file of the quick inbox), and why it never goes to the API ("" = it may)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FeedSource:
    path: Path
    sha256: str
    shown: str                      # as named in the output ('inbox/Scan....pdf', or the path given)
    remove_after: bool = False      # a file of the quick inbox: removed after the verified ingest
    blocked: str = ""               # the reason it never reaches the API
    duplicate_of: str = ""          # shown name of the first source with the same bytes in this run

    @property
    def name(self) -> str:
        return self.path.name
