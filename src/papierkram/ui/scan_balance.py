"""The page accounting of the scanner stacks for the overview - exactly what 'papierkram scan stand' reports in
its section 'Ordnung' (GroupingStatus on the scan store under the data dir: the cache only, no API, nothing
written), including the pages of documents Gunnar took out of the archive ('entfernt', with their document
count), so the classes add up to 'seiten' exactly as there. None when no stack was ever read in; a store that cannot be read is a 'fehler' text (details in the
log), never a failure of the overview."""
from __future__ import annotations

import logging

from ..core.data_dir import DataDir
from ..documents.scan.grouping.grouping_status import GroupingStatus
from ..documents.scan.scan_error import ScanError
from ..documents.scan.scan_store import ScanStore

log = logging.getLogger("papierkram.ui.scan_balance")


class ScanBalance:
    UNREADABLE = "Der Scan-Speicher ließ sich nicht lesen, Gunnar - 'papierkram scan stand' nennt den Grund."
    COMMAND = "papierkram scan stand"

    def __init__(self, data_dir: DataDir):
        self.data_dir = data_dir

    def to_dict(self) -> dict | None:
        store = ScanStore(self.data_dir)
        try:
            if not store.feeds():
                return None
            status = GroupingStatus(store)
        except (ScanError, OSError, ValueError, KeyError, TypeError):
            log.warning("scan store not readable for the overview", exc_info=True)
            return {"fehler": self.UNREADABLE, "befehl": self.COMMAND}
        s = status.summary
        return {"fehler": None, "befehl": self.COMMAND, "geordnet": bool(status.plan.origin or status.plan.documents),
                "stapel": s.feeds, "seiten": s.pages, "dokumente": s.documents, "in_dokumenten": s.document_pages,
                "leer": s.empty, "sichtschutz": s.privacy, "trenner": s.separators, "dubletten": s.duplicates,
                "unklar": s.unclear, "entfernt": s.removed_pages, "entfernte_dokumente": s.removed_documents,
                "fehlende_seiten": s.missing_pages, "bilanz_stimmt": s.balanced,
                "probleme": len(status.accounting.problems)}
