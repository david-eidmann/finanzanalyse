"""One stored signature of a person: number (stable, never reused while the folder exists), pen ('kuli',
'filzstift', 'unbekannt'), where it came from, pixel size, the day it was added and whether the sheet import was
unsure about it (maybe two signatures merged) - an unsure variant is never drawn at random."""
from __future__ import annotations

import dataclasses
import datetime


@dataclasses.dataclass(frozen=True)
class SignatureVariant:
    PENS = ("kuli", "filzstift", "unbekannt")

    number: int
    pen: str
    origin: str
    width: int
    height: int
    added: datetime.date
    unsure: bool = False

    @property
    def file_name(self) -> str:
        return f"{self.number}.png"

    def describe(self) -> str:
        flag = ", unsicher" if self.unsure else ""
        return f"Nr. {self.number}: {self.pen}, {self.width} x {self.height} Pixel{flag} ({self.origin})"

    def as_json(self) -> dict:
        return {"nr": self.number, "stift": self.pen, "herkunft": self.origin, "breite": self.width,
                "hoehe": self.height, "angelegt": self.added.isoformat(), "unsicher": self.unsure}
