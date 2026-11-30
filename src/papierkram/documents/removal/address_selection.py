"""What a selection by mail address found: the documents to remove (every provenance a mail to or from
one of the addresses), the documents that stay although one of their provenances matches (with the
provenances that keep them), and a note when the mail index could not be asked."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..archive.archived_document import ArchivedDocument
from ..archive.provenance import Provenance


@dataclass
class AddressSelection:
    chosen: list[ArchivedDocument] = field(default_factory=list)
    kept: list[tuple[ArchivedDocument, list[Provenance]]] = field(default_factory=list)
    note: str = ""
