"""When a form template ticks a check box: always (True), never (False), or when a field of a role's card has one
of the given values ('kontoinhaber.anrede' ist 'Herr'; compared without case). A box whose role is open stays as
it is."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass(frozen=True)
class BoxRule:
    fixed: bool | None = None
    role: str | None = None
    field: str | None = None
    equals: tuple[str, ...] = ()

    def describe(self) -> str:
        if self.fixed is not None:
            return "immer an" if self.fixed else "immer aus"
        return f"an, wenn {self.role}.{self.field} = {' oder '.join(self.equals)}"
