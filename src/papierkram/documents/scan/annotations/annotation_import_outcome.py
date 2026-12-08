"""What reading one downloaded file of the review page brought (AnnotationImport)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .annotation import Annotation
from .annotation_file import AnnotationFile


@dataclass
class AnnotationImportOutcome:
    file: AnnotationFile
    new: list[Annotation] = field(default_factory=list)
    known: int = 0
    unknown: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    repeated: dict | None = None               # the earlier reading of the same file, if any

    def to_dict(self) -> dict:
        return {"datei": self.file.name, "sha256": self.file.sha256, "neu": [a.to_dict() for a in self.new],
                "bekannt": self.known, "unbekannt": self.unknown, "fehlerhaft": self.file.problems,
                "hinweise": self.notes, "schon_eingelesen": self.repeated["eingelesen"] if self.repeated else None}
