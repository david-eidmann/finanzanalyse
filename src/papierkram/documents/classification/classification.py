"""The three classification values of one document: wichtigkeit 1..10 (None = unknown), kategorie and
unterkategorie (keys of regeln/einstufung.toml, "" = unknown)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Classification:
    wichtigkeit: int | None = None
    kategorie: str = ""
    unterkategorie: str = ""

    @property
    def pair(self) -> str:
        """'kategorie/unterkategorie' (or just the main category, or "")"""
        return "/".join(p for p in (self.kategorie, self.unterkategorie) if p)

    def value(self, field: str):
        return getattr(self, field)
