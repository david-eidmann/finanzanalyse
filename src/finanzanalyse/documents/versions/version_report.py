"""What a versions run found - never a link: certain pairs not yet linked ("sicher dasselbe Papier",
listed with the command that links them by hand), possible pairs ("mögliche Dublette"), fingerprints
back-filled from the originals' text layers ('dubletten suchen'; dry run: would be), a check that
failed (after an intake); for 'dubletten liste' also the existing groups and the links that point
nowhere. Linking happens only by hand ('dubletten verknuepfen', VersionLinker.link)."""
from __future__ import annotations

import dataclasses

from ..archive.archived_document import ArchivedDocument
from .pair_verdict import PairVerdict


@dataclasses.dataclass
class VersionReport:
    NOTHING_LINKED = (f"nichts verknüpft - verknüpft wird nur von Hand: '{PairVerdict.LINK_COMMAND} <haupt> "
                      "<fassung>' (der genaue Befehl steht bei jedem Paar)")

    dry_run: bool = False
    possible: list[PairVerdict] = dataclasses.field(default_factory=list)
    pending: list[PairVerdict] = dataclasses.field(default_factory=list)   # certain, not yet linked
    groups: list[tuple[ArchivedDocument, list[ArchivedDocument]]] = dataclasses.field(default_factory=list)
    invalid: list[tuple[str, str, str]] = dataclasses.field(default_factory=list)   # (path, fassung_von, why)
    fingerprints: list[str] = dataclasses.field(default_factory=list)   # index paths back-filled
    unreadable: list[str] = dataclasses.field(default_factory=list)     # 'path: reason' (text layer not read)
    failures: list[str] = dataclasses.field(default_factory=list)       # the check failed: why
    documents: int = 0
    pairs_checked: int = 0
    texts_compared: int = 0

    def to_dict(self) -> dict:
        return {"probelauf": self.dry_run, "hinweis": self.NOTHING_LINKED,
                "sicher_noch_nicht_verknuepft": [p.to_dict() for p in self.pending],
                "moegliche_dubletten": [p.to_dict() for p in self.possible],
                "gruppen": [{"hauptdokument": m.sha256, "datei": m.file_name,
                             "fassungen": [{"id": v.sha256, "datei": v.file_name} for v in versions]}
                            for m, versions in self.groups],
                "ungueltig": [{"pfad": p, "fassung_von": s, "grund": why} for p, s, why in self.invalid],
                "textabdruck_ergaenzt": list(self.fingerprints), "nicht_lesbar": list(self.unreadable),
                "fehlgeschlagen": list(self.failures), "dokumente": self.documents,
                "paare_geprueft": self.pairs_checked, "texte_verglichen": self.texts_compared}
