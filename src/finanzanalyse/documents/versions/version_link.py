"""One link made (or, in a dry run, that would be made): this version now points at that main document
(fassung_von), and why. A link is a pointer only - nothing is taken over between the two sidecars."""
from __future__ import annotations

from dataclasses import dataclass

from ..archive.archived_document import ArchivedDocument


@dataclass(frozen=True)
class VersionLink:
    main: ArchivedDocument
    version: ArchivedDocument
    reason: str

    def line(self) -> str:
        return (f"{self.version.sha256[:8]} {self.version.file_name} ist Fassung von {self.main.sha256[:8]} "
                f"{self.main.file_name} ({self.reason})")

    def to_dict(self) -> dict:
        return {"hauptdokument": self.main.sha256, "hauptdatei": self.main.file_name,
                "fassung": self.version.sha256, "fassungsdatei": self.version.file_name, "grund": self.reason}
