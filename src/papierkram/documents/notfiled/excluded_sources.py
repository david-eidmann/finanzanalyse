"""The blocking entries of the exclusion record (ExclusionRecord.blocking), as the intake asks them:
by place key (NotFiledKey - asked before a source is opened, hashed or unpacked) and by content
(SHA-256 - asked once the bytes are hashed anyway: the same content at another place stays out too)."""
from __future__ import annotations

from .exclusion_entry import ExclusionEntry


class ExcludedSources:
    def __init__(self, entries: list[ExclusionEntry] = ()):
        blocking = [e for e in entries if e.blocks]
        self._by_key = {e.schluessel: e for e in blocking}
        self._by_sha = {e.id: e for e in blocking if e.id}

    def __bool__(self) -> bool:
        return bool(self._by_key)

    def by_key(self, source_key: str) -> ExclusionEntry | None:
        return self._by_key.get(source_key)

    def by_sha(self, sha256: str) -> ExclusionEntry | None:
        return self._by_sha.get(sha256) if sha256 else None
