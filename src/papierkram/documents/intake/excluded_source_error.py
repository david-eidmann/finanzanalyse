"""A source Gunnar excluded ('papierkram dokumente ausschliessen --ja': its place or its content is on
the exclusion record): the intake leaves it out on purpose - not opened, not sent, not archived, never
retried (also not with --nochmal); on the list 'nicht aufgenommen' as 'ausgeschlossen' (ausgelassen,
not a failure)."""
from __future__ import annotations

from ..notfiled.exclusion_entry import ExclusionEntry
from .intake_error import IntakeError


class ExcludedSourceError(IntakeError):
    def __init__(self, name: str, entry: ExclusionEntry):
        super().__init__(f"{name}: {entry.text()}")
        self.entry = entry
