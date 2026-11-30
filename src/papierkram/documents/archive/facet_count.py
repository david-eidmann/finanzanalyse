"""One bar of an archive statistic / one choice of a list filter: what is shown (label), the value to
filter by (key: tag key, SenderKey, Akte key, year, origin kind), how many papers, and a description
(tags: the catalogue's beschreibung, else "")."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FacetCount:
    label: str
    key: str
    count: int
    description: str = ""
