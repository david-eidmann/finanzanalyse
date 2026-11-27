"""One line of the Fehlliste: what is missing, why it is worth getting (wozu) and where it
probably is (wo). Higher priority = more useful, shown first."""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class MissingItem:
    priority: int                  # 0..100
    akte_key: str | None           # None: not tied to an Akte (e.g. a recurring payment without Akte)
    what: str
    why: str
    where: str
    source: str = ""               # provider name, filled in by MissingList

    def sort_key(self):
        return (-self.priority, self.akte_key or "", self.what)

    def to_dict(self) -> dict:
        return asdict(self)
