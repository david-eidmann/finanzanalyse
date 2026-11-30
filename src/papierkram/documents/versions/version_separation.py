"""What 'dubletten trennen <a> <b>' did: the link of the version to its main removed (unlinked) or,
for two files that were not linked, only Gunnar's decision 'not the same paper' recorded - in both
cases nicht_fassung_von in the sidecar of written, so the matcher never proposes the pair again."""
from __future__ import annotations

from dataclasses import dataclass

from ..archive.archived_document import ArchivedDocument


@dataclass(frozen=True)
class VersionSeparation:
    written: ArchivedDocument      # the document whose sidecar now names the other in nicht_fassung_von
    other: ArchivedDocument
    unlinked: bool                 # written was a version of other and is now shown on its own

    def text(self) -> str:
        a, b = f"{self.written.sha256[:8]} {self.written.file_name}", f"{self.other.sha256[:8]}"
        if self.unlinked:
            return (f"Gunnar, {a} ist keine Fassung von {b} mehr und wird wieder für sich gezeigt - mit seinen "
                    "eigenen Schlagwörtern, Akten und Fristen, wie vor dem Verknüpfen; das Paar wird nie wieder "
                    "vorgeschlagen.")
        return f"Gunnar, vermerkt: {a} und {b} sind nicht dasselbe Papier - das Paar wird nie wieder vorgeschlagen."

    def to_dict(self) -> dict:
        return {"geschrieben": self.written.sha256, "anderes": self.other.sha256, "getrennt": self.unlinked}
