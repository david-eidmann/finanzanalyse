"""One document of a removal as the preview shows it and the removal carries it out: the document,
its own open deadlines and Handlungsbedarf (shown prominently, they do not block), its booking links
(dropped, kept in the record), and the version links to repair:

- followers: the files that stay and name it in fassung_von - the first by MainChoice becomes the main
  document of the rest (new_main loses its fassung_von, the others point to it);
- a removed version (fassung_von set): its main document keeps everything - a link is a pointer in the
  version's sidecar only, so nothing points to the removed file afterwards."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..archive.archived_document import ArchivedDocument
from ..archive.deadline_entry import DeadlineEntry


@dataclass
class RemovalItem:
    document: ArchivedDocument
    deadlines: list[DeadlineEntry] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)
    followers: list[ArchivedDocument] = field(default_factory=list)
    new_main: ArchivedDocument | None = None

    @property
    def sha256(self) -> str:
        return self.document.sha256
