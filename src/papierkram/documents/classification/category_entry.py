"""One category of regeln/einstufung.toml: key (a-z0-9_), title shown to Gunnar, description for the
prompt; a main category carries its sub-categories (each with no subs itself)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CategoryEntry:
    key: str
    title: str
    description: str = ""
    subs: tuple["CategoryEntry", ...] = ()

    def sub(self, key: str) -> "CategoryEntry | None":
        return next((s for s in self.subs if s.key == key), None)
