"""A ref ('papierkram dokumente zeige <ref>') that finds nothing in the index may mean a document whose
sidecar cannot be read (or that the index refused): it is still in the archive and found here by
the hash in its file name, confirmed by hashing its original for a longer id prefix, or by its
file name - so the command can say which file to repair instead of "Kein Dokument"."""
from __future__ import annotations

from ...core.file_hash import FileHash
from .archive_problem import ArchiveProblem
from .archive_repository import ArchiveRepository
from .document_store import DocumentStore
from .sidecar import Sidecar
from .stored_name import StoredName


class HiddenDocumentLookup:
    def __init__(self, store: DocumentStore, problems: list[ArchiveProblem]):
        self.store = store
        self.problems = [p for p in problems if p.hides_document]

    def matching(self, ref: str) -> ArchiveProblem | None:
        for problem in self.problems:
            path = self.store.path_of(problem.path)
            name = StoredName.parse(path.name)
            if name is None:
                continue
            original = self.store.original_of(path) if name.is_sidecar else path
            if self._matches(ref, name, original):
                return problem
        return None

    @staticmethod
    def _matches(ref: str, name: StoredName, original) -> bool:
        if ArchiveRepository.is_id_prefix(ref):
            low = ref.strip().lower()
            if not name.hash8.startswith(low[:8]):
                return False
            return len(low) <= len(name.hash8) or (original is not None and FileHash.sha256(original).startswith(low))
        wanted = ArchiveRepository.file_name(ref).lower()
        stem = wanted[:-len(Sidecar.SUFFIX)] if wanted.endswith(Sidecar.SUFFIX) else wanted.rsplit(".", 1)[0]
        return stem == name.stem.lower()
