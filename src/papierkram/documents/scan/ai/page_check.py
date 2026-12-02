"""The cheap check of a probably empty page (stage 'pruefen'): leer | sichtschutz | inhalt | unklar."""
from __future__ import annotations

from dataclasses import dataclass

from .record_fields import RecordFields


@dataclass(frozen=True)
class PageCheck:
    model: str
    prompt_version: int
    art: str
    grund: str
    usage: dict
    usd: str
    datum: str

    FIELDS = ("model", "prompt_version", "art", "grund", "usage", "usd", "datum")
    ARTS = ("leer", "sichtschutz", "inhalt", "unklar")

    def __post_init__(self):
        if self.art not in self.ARTS:
            raise ValueError(f"PageCheck: Art {self.art!r} unbekannt")

    @property
    def empty(self) -> bool:
        """the check calls the page empty (blank or privacy pattern)"""
        return self.art in ("leer", "sichtschutz")

    def to_dict(self) -> dict:
        return {"model": self.model, "prompt_version": self.prompt_version, "art": self.art, "grund": self.grund,
                "usage": dict(self.usage), "usd": self.usd, "datum": self.datum}

    @classmethod
    def from_dict(cls, data: dict) -> "PageCheck":
        RecordFields.check(data, cls.FIELDS, "PageCheck")
        return cls(model=str(data["model"]), prompt_version=int(data["prompt_version"]), art=str(data["art"]),
                   grund=str(data["grund"]), usage=dict(data["usage"]), usd=str(data["usd"]),
                   datum=str(data["datum"]))
