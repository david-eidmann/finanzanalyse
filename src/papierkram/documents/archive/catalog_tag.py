"""One [[tag]] of regeln/tags.toml: display name, description, narrower and related tags (as keys)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CatalogTag:
    name: str
    key: str
    beschreibung: str
    umfasst: tuple[str, ...] = ()
    verwandt: tuple[str, ...] = ()
