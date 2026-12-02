"""One measure of PaperTraits: a key ('abschrift'), a German title, its segments and how they relate -
'anteil' (a partition: every paper of the base is in exactly one segment; PaperTraits adds the catch-all
'sonstige' so that nothing drops out) or 'hinweise' (independent flags, a paper may have several or none).
among: SQL condition (on alias d) of the base the measure counts in ('' = every paper); base_title says it."""
from __future__ import annotations

from dataclasses import dataclass

from .trait_segment import TraitSegment


@dataclass(frozen=True)
class TraitMeasure:
    PARTITION, FLAGS = "anteil", "hinweise"

    key: str
    title: str
    kind: str
    segments: tuple[TraitSegment, ...]
    among: str = ""
    base_title: str = "Papiere"
    note: str = ""

    def segment(self, key: str) -> TraitSegment | None:
        return next((s for s in self.segments if s.key == key), None)
