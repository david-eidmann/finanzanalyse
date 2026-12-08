"""One of Gunnar's marks from the review page, as kept in scan/anmerkungen.json.

target 'seite': page = the page hash, ref = the page reference ('12.3', stable: feed number and page of the feed);
target 'dokument': page = the hash of the document's first page when Gunnar marked it (the document is the one
that holds this page now), document = its number then (a hint only).
mark: a name of AnnotationMarks.names(); value: the rotation ('90') or the separator code; text: the free text
or the separator slip's text. state: offen | umgesetzt | verworfen; step: what 'anwenden' did (or the agent's
note through 'erledigt'). identity: what makes two marks the same - reading the same file twice adds nothing."""
from __future__ import annotations

from dataclasses import dataclass, replace

from ..scan_error import ScanError
from ..scan_json import ScanJson
from .annotation_marks import AnnotationMarks


@dataclass(frozen=True)
class Annotation:
    id: str
    target: str
    page: str
    mark: str
    ref: str = ""
    document: int | None = None
    value: str = ""
    text: str = ""
    set_at: str = ""
    read_at: str = ""
    source: str = ""
    source_sha256: str = ""
    state: str = "offen"
    step: str = ""
    note: str = ""
    done_at: str = ""

    TARGETS = ("seite", "dokument")
    STATES = ("offen", "umgesetzt", "verworfen")
    KEYS = ("id", "ziel", "seite", "marke", "ref", "dokument", "wert", "text", "gesetzt", "eingelesen", "herkunft",
            "herkunft_sha256", "stand", "schritt", "notiz", "erledigt")

    def __post_init__(self):
        if self.target not in self.TARGETS:
            raise ScanError(f"Anmerkung {self.id}: Ziel {self.target!r} unbekannt")
        if self.state not in self.STATES:
            raise ScanError(f"Anmerkung {self.id}: Stand {self.state!r} unbekannt")

    @staticmethod
    def identity_of(target: str, page: str, ref: str, mark: str, value: str, text: str) -> str:
        """the same string the review page's script builds (MarkingAssets: identity)"""
        prefix = "p" if target == "seite" else "d"
        return f"{prefix}:{page}|{ref if target == 'seite' else ''}|{mark}|{value}|{text}"

    @property
    def identity(self) -> str:
        return self.identity_of(self.target, self.page, self.ref, self.mark, self.value, self.text)

    def what(self) -> str:
        """the mark in Gunnar's words: 'drehen 90°', 'Trennblatt V1 „Text“', 'Anmerkung: „…“'"""
        text = AnnotationMarks.label(self.mark)
        if self.mark == "drehen":
            return f"{text} {self.value}°"
        if self.mark == AnnotationMarks.SEPARATOR:
            return f"{text} {self.value}" + (f" „{self.text}“" if self.text else "")
        return text + (f": „{self.text}“" if self.text else "")

    @property
    def is_open(self) -> bool:
        return self.state == "offen"

    def closed(self, state: str, step: str, at: str, note: str = "") -> "Annotation":
        return replace(self, state=state, step=step, done_at=at, note=note or self.note)

    def to_dict(self) -> dict:
        return {"id": self.id, "ziel": self.target, "seite": self.page, "marke": self.mark, "ref": self.ref,
                "dokument": self.document, "wert": self.value, "text": self.text, "gesetzt": self.set_at,
                "eingelesen": self.read_at, "herkunft": self.source, "herkunft_sha256": self.source_sha256,
                "stand": self.state, "schritt": self.step, "notiz": self.note, "erledigt": self.done_at}

    @classmethod
    def from_dict(cls, data: dict, where: str) -> "Annotation":
        ScanJson.fields(data, cls.KEYS, where)
        return cls(id=data["id"], target=data["ziel"], page=data["seite"], mark=data["marke"], ref=data["ref"],
                   document=data["dokument"], value=data["wert"], text=data["text"], set_at=data["gesetzt"],
                   read_at=data["eingelesen"], source=data["herkunft"], source_sha256=data["herkunft_sha256"],
                   state=data["stand"], step=data["schritt"], note=data["notiz"], done_at=data["erledigt"])
