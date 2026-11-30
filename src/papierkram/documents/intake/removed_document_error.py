"""The content of a file was removed from the archive by Gunnar ('papierkram dokumente entfernen --ja', its
SHA-256 is on the removal record): the intake leaves it out on purpose - nothing read, nothing sent,
not archived; on the list 'nicht aufgenommen' as 'entfernt' (ausgelassen, not a failure)."""
from __future__ import annotations

from ..removal.removal_entry import RemovalEntry
from .intake_error import IntakeError


class RemovedDocumentError(IntakeError):
    def __init__(self, name: str, entry: RemovalEntry):
        super().__init__(f"{name}: von Gunnar entfernt am {entry.entfernt_am:%d.%m.%Y} ({entry.grund}) - "
                         f"wieder zulassen: 'papierkram dokumente entfernen --wiederzulassen {entry.id[:8]}'")
        self.entry = entry
