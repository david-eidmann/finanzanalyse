"""A former document folder of akten/ (dokumente/ of an Akte or _unsortiert/) as a migration hint of
'papierkram akten sync': how many of its files the archive already holds (same SHA-256) and how many
still wait for 'papierkram dokumente uebernehmen'. A hint, never an error."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LegacyFolder:
    folder: str          # 'akten/<bereich>/<akte>/dokumente' or 'akten/_unsortiert'
    akte_key: str | None
    in_archive: int      # files whose content is already archived
    pending: int         # files not yet in the archive

    def lines(self) -> list[str]:
        result = []
        if self.pending:
            result.append(f"{self.folder}: {self.pending} Datei(en) noch nicht im Archiv - "
                          "'papierkram dokumente uebernehmen'")
        if self.in_archive:
            result.append(f"{self.folder}: {self.in_archive} Datei(en) schon im Archiv - "
                          "kann aus git entfernt werden")
        return result

    def to_dict(self) -> dict:
        return {"ordner": self.folder, "akte": self.akte_key, "im_archiv": self.in_archive,
                "nicht_im_archiv": self.pending}
