"""One file in the manifest of a mirrored tree (see TreeManifest)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ManifestEntry:
    sha256: str
    size: int
    added: str                    # ISO date this content was first backed up
    missing_since: str | None = None
    # SHA-256 of earlier contents of this path; their copies stay in the cloud as <tree>/<sha>.age
    replaced: list[str] = field(default_factory=list)
