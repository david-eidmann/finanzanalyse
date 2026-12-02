"""The planned documents Gunnar took out of the archive himself ('papierkram dokumente entfernen'), derived at run
time from the archive's removal record (RemovalRecord, read only through its class) over the plan's filing
states - never stored in the plan, so '--wiederzulassen' takes effect on the next run without any change there.

- reasons(plan): D-number -> the reason of the removal, for every document whose CURRENT filing (archive sha256)
  a still blocking entry names - also a document the intake already found removed when it was filed (empty path).
  Its pages are status 'entfernt' in the page accounting: counted, never a fault, never sent anywhere.
- readmitted(doc): its current filing is named only by re-admitted entries - the filing stage files it again
  when it is not in the archive (header and transcript from the scan cache, no call).
A document changed by hand after filing (filing not current) is neither: the next run files it anew.
An unreadable record is a ScanError (fail closed, like the intake)."""
from __future__ import annotations

from ...documents_error import DocumentsError
from ...removal.removal_entry import RemovalEntry
from ...removal.removal_record import RemovalRecord
from ....core.data_dir import DataDir
from ..scan_error import ScanError
from .plan_document import PlanDocument


class RemovedDocuments:
    def __init__(self, entries: list[RemovalEntry] = ()):
        self._blocking = {e.id: e for e in entries if e.blocks}
        self._readmitted = {e.id for e in entries if not e.blocks}

    @classmethod
    def of_store(cls, store) -> "RemovedDocuments":
        """the removal record of the data directory that holds the scan store"""
        record = RemovalRecord(DataDir(store.paths.root.parent))
        try:
            return cls(record.entries())
        except DocumentsError as e:
            raise ScanError(f"Gunnar, der Vermerk der entfernten Dokumente ist nicht lesbar: {e}") from e

    def entry(self, doc: PlanDocument) -> RemovalEntry | None:
        """the blocking removal entry of doc's current filing (None: not removed)"""
        if doc.filing is None or not doc.filing.current or not doc.filing.sha256:
            return None
        return self._blocking.get(doc.filing.sha256)

    def reasons(self, plan) -> dict[int, str]:
        found = {}
        for doc in plan.documents:
            entry = self.entry(doc)
            if entry is not None:
                found[doc.nr] = entry.grund
        return found

    def readmitted(self, doc: PlanDocument) -> bool:
        return (doc.filing is not None and doc.filing.current and doc.filing.sha256 in self._readmitted
                and doc.filing.sha256 not in self._blocking)
