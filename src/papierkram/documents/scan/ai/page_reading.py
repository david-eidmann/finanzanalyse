"""One reading of a scanned page by a reader model, as cached in the page record.

edge: long edge in px of the image sent; sent_rotation: degrees clockwise applied to the stored page before
sending; answer: the schema fields of PagePrompt (validated when the reading was made); role: 'lesen' (the
reader) or 'klaeren' (the second reading by the clarifying model). The current reading of a page is the last
one in PageRecord.readings; ReadingComparison flags disagreements between the reader and the second reading."""
from __future__ import annotations

from dataclasses import dataclass, field

from .record_fields import RecordFields


@dataclass(frozen=True)
class PageReading:
    model: str
    prompt_version: int
    edge: int
    sent_rotation: int
    usage: dict
    usd: str
    datum: str
    answer: dict = field(default_factory=dict)
    role: str = "lesen"

    FIELDS = ("model", "prompt_version", "edge", "sent_rotation", "usage", "usd", "datum", "answer", "role")
    ROLES = ("lesen", "klaeren")

    def __post_init__(self):
        if self.role not in self.ROLES:
            raise ValueError(f"PageReading: Rolle {self.role!r} unbekannt")

    @property
    def rotation(self) -> int:
        """degrees clockwise that make the stored page upright"""
        return (self.sent_rotation + int(self.answer.get("drehung", 0) or 0)) % 360

    @property
    def art(self) -> str:
        return self.answer.get("art", "unklar")

    @property
    def text(self) -> str:
        return self.answer.get("transkript", "") or ""

    def to_dict(self) -> dict:
        return {"model": self.model, "prompt_version": self.prompt_version, "edge": self.edge,
                "sent_rotation": self.sent_rotation, "usage": dict(self.usage), "usd": self.usd,
                "datum": self.datum, "answer": dict(self.answer), "role": self.role}

    @classmethod
    def from_dict(cls, data: dict) -> "PageReading":
        RecordFields.check(data, cls.FIELDS, "PageReading")
        return cls(model=str(data["model"]), prompt_version=int(data["prompt_version"]), edge=int(data["edge"]),
                   sent_rotation=int(data["sent_rotation"]), usage=dict(data["usage"]), usd=str(data["usd"]),
                   datum=str(data["datum"]), answer=dict(data["answer"]), role=str(data["role"]))
