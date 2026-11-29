"""What a versions run did or found: links made (dry run: would be made), possible pairs ("mögliche
Dublette", only listed), fingerprints back-filled from the originals' text layers, groups not linked
and why; for 'dubletten liste' also the existing groups and the links that point nowhere."""
from __future__ import annotations

import dataclasses

from ..archive.archived_document import ArchivedDocument
from .pair_verdict import PairVerdict
from .version_link import VersionLink


@dataclasses.dataclass
class VersionReport:
    dry_run: bool = False
    links: list[VersionLink] = dataclasses.field(default_factory=list)
    possible: list[PairVerdict] = dataclasses.field(default_factory=list)
    pending: list[PairVerdict] = dataclasses.field(default_factory=list)   # liste: certain, not yet linked
    groups: list[tuple[ArchivedDocument, list[ArchivedDocument]]] = dataclasses.field(default_factory=list)
    invalid: list[tuple[str, str, str]] = dataclasses.field(default_factory=list)   # (path, fassung_von, why)
    fingerprints: list[str] = dataclasses.field(default_factory=list)   # index paths back-filled
    unreadable: list[str] = dataclasses.field(default_factory=list)     # 'path: reason' (text layer not read)
    failures: list[str] = dataclasses.field(default_factory=list)       # groups not linked: why
    documents: int = 0
    pairs_checked: int = 0
    texts_compared: int = 0

    @property
    def empty(self) -> bool:
        return not (self.links or self.possible or self.failures)

    def to_dict(self) -> dict:
        return {"probelauf": self.dry_run, "verknuepft": [l.to_dict() for l in self.links],
                "moegliche_dubletten": [p.to_dict() for p in self.possible],
                "sicher_noch_nicht_verknuepft": [p.to_dict() for p in self.pending],
                "gruppen": [{"hauptdokument": m.sha256, "datei": m.file_name,
                             "fassungen": [{"id": v.sha256, "datei": v.file_name} for v in versions]}
                            for m, versions in self.groups],
                "ungueltig": [{"pfad": p, "fassung_von": s, "grund": why} for p, s, why in self.invalid],
                "textabdruck_ergaenzt": list(self.fingerprints), "nicht_lesbar": list(self.unreadable),
                "fehlgeschlagen": list(self.failures), "dokumente": self.documents,
                "paare_geprueft": self.pairs_checked, "texte_verglichen": self.texts_compared}
