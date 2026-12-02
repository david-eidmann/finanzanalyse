"""Which grouping produced the plan: model, prompt version, the key of its whole input (sha256 over the
window keys), date, and how many windows/calls it took."""
from __future__ import annotations

from dataclasses import dataclass

from ..scan_error import ScanError


@dataclass(frozen=True)
class GroupingOrigin:
    model: str
    prompt_version: int
    input_key: str
    date: str
    windows: int = 0
    clarify_model: str = ""

    KEYS = ("modell", "prompt_version", "eingabe", "datum", "fenster", "klaer_modell")

    def to_dict(self) -> dict:
        return {"modell": self.model, "prompt_version": self.prompt_version, "eingabe": self.input_key,
                "datum": self.date, "fenster": self.windows, "klaer_modell": self.clarify_model}

    @classmethod
    def from_dict(cls, data: dict) -> "GroupingOrigin":
        if not isinstance(data, dict) or set(data) != set(cls.KEYS):
            raise ScanError(f"stapel.json: 'ordnung' hat nicht die Felder {cls.KEYS}: {data!r}")
        return cls(model=str(data["modell"]), prompt_version=int(data["prompt_version"]),
                   input_key=str(data["eingabe"]), date=str(data["datum"]), windows=int(data["fenster"]),
                   clarify_model=str(data["klaer_modell"]))
