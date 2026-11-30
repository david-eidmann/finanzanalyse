"""One result of DocumentStore.walk(): a slot, and either the document read from it, the id the
caller already knew for it (unchanged sidecar, not parsed again) or the problem that keeps it out of
the index."""
from __future__ import annotations

from dataclasses import dataclass

from .archive_problem import ArchiveProblem
from .store_slot import StoreSlot
from .stored_document import StoredDocument


@dataclass(frozen=True)
class StoreItem:
    slot: StoreSlot
    document: StoredDocument | None = None
    known_id: str | None = None
    problem: ArchiveProblem | None = None

    @property
    def ok(self) -> bool:
        return self.problem is None

    @property
    def sha256(self) -> str | None:
        return self.document.sha256 if self.document is not None else self.known_id
