"""One version group as it will be written: its main document and every member whose sidecar must
change (fassung_von set or re-pointed to the main), with the reason. clear_main: the main itself
still has a fassung_von (it was a version, or its link pointed nowhere) - removed when written."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..archive.archived_document import ArchivedDocument


@dataclass
class PlannedGroup:
    main: ArchivedDocument
    joining: list[tuple[ArchivedDocument, str]] = field(default_factory=list)

    @property
    def clear_main(self) -> bool:
        return bool(self.main.version_of)
