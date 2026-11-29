"""One archived document as the matcher sees it: folded sender and reference keys, the text
fingerprint (the sidecar's, or one 'dubletten suchen --dry-run' would back-fill), its version group
and Gunnar's 'not the same paper' decisions. The transcript (PaperText) is set only when a pair
survives the cheap checks - most documents are never read."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..archive.archived_document import ArchivedDocument
from .paper_text import PaperText
from .reference_key import ReferenceKey
from .sender_key import SenderKey


@dataclass
class VersionCandidate:
    document: ArchivedDocument
    fingerprint: str
    sender: str
    references: frozenset[str]
    text: PaperText | None = field(default=None, repr=False)

    @classmethod
    def of(cls, document: ArchivedDocument, fingerprint: str | None = None) -> "VersionCandidate":
        refs = frozenset(k for k in (ReferenceKey.of(r.wert) for r in document.references) if k)
        return cls(document, fingerprint if fingerprint is not None else document.text_fingerprint,
                   SenderKey.of(document.sender), refs)

    @property
    def sha256(self) -> str:
        return self.document.sha256

    @property
    def group(self) -> str:
        """the id of the paper this file belongs to: its main document, else itself"""
        return self.document.main_sha or self.document.sha256

    def separated_from(self, other: "VersionCandidate") -> bool:
        """Gunnar decided (nicht_fassung_von, either sidecar) that these are not the same paper"""
        return other.sha256 in self.document.not_version_of or self.sha256 in other.document.not_version_of

    def blocks(self) -> set[str]:
        """keys under which a file without a document date meets its possible partners: a strong
        reference, or the same folded sender (a sender spelled longer is only met through a shared
        reference - such a pair could only ever be 'possible', a link needs both dates)"""
        result = {f"r:{k}" for k in self.references if ReferenceKey.is_strong(k)}
        if self.sender:
            result.add(f"s:{self.sender}")
        return result
