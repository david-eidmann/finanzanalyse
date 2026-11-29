"""An Akte found by the AkteMatcher and the reference that matched."""
from __future__ import annotations

from dataclasses import dataclass

from ..archive.reference import Reference


@dataclass(frozen=True)
class AkteMatch:
    akte: str
    reference: Reference

    def text(self) -> str:
        return f"{self.akte} (über {self.reference.art} {self.reference.wert})"
