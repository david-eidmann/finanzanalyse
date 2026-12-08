"""One placeholder of a value expression: '{kontoinhaber.name_komma}', '{konto.iban:gruppen}', '{heute:ttmmjjjj}'.
source is a role of the template (or, in a value given on the command line, also a card's kuerzel or a person's
rolle), or 'heute' - the date of the form (today unless --datum)."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True)
class ValueReference:
    TODAY = "heute"

    source: str
    field: str | None
    fmt: str | None

    @property
    def is_today(self) -> bool:
        return self.source == self.TODAY

    def __str__(self) -> str:
        name = self.source + (f".{self.field}" if self.field else "")
        return "{" + name + (f":{self.fmt}" if self.fmt else "") + "}"
