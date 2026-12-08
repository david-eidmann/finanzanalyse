"""One field of a PDF form as 'karten formular felder' lists it: full name, kind, current value, MaxLen, the
states of a check box, the page (1-based) and the rectangle of its first widget (PDF points, origin bottom left)."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass
class FormField:
    TEXT = "text"
    CHECKBOX = "ankreuzfeld"
    RADIO = "optionsfeld"
    BUTTON = "schaltflaeche"
    CHOICE = "auswahl"
    SIGNATURE = "signaturfeld"
    OTHER = "sonst"
    OFF = "/Off"

    name: str
    kind: str
    value: str | None                     # text, or the state name of a check box ('/Ja', '/Off')
    max_len: int | None = None
    states: tuple[str, ...] = ()          # appearance states of a check box, e.g. ('/Ja', '/Off')
    page: int | None = None
    rect: tuple[float, float, float, float] | None = None

    @property
    def fillable(self) -> bool:
        return self.kind in (self.TEXT, self.CHECKBOX)

    @property
    def on_state(self) -> str | None:
        """the 'checked' state of a check box ('/Ja', '/Yes', '/On' …); None when the box has none or several"""
        on = [s for s in self.states if s != self.OFF]
        return on[0] if len(on) == 1 else None

    @property
    def checked(self) -> bool:
        return self.kind == self.CHECKBOX and self.value not in (None, "", self.OFF)

    def as_json(self, value: str | None) -> dict:
        return {"name": self.name, "art": self.kind, "wert": value, "max_laenge": self.max_len,
                "zustaende": list(self.states), "seite": self.page,
                "rechteck": [round(v, 1) for v in self.rect] if self.rect else None}
