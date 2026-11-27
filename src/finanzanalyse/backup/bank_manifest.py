"""The manifest of the raw bank files in the cloud: relative path (below daten/bank, '/'-separated)
-> sha256, size, first backed up. It only grows: a file deleted locally keeps its entry (marked
with missing_since), so a restore can still bring it back. Stored encrypted as JSON."""
from __future__ import annotations

import datetime
import json
from dataclasses import asdict

from ..core.errors import BackupError
from .manifest_entry import ManifestEntry


class BankManifest:
    VERSION = 1

    def __init__(self, entries: dict[str, ManifestEntry] | None = None):
        self.entries: dict[str, ManifestEntry] = dict(entries or {})

    @classmethod
    def from_json(cls, data: bytes) -> "BankManifest":
        try:
            doc = json.loads(data.decode("utf-8"))
            if doc.get("version") != cls.VERSION:
                raise ValueError(f"unknown version {doc.get('version')!r}")
            return cls({path: ManifestEntry(**e) for path, e in doc["files"].items()})
        except (ValueError, KeyError, TypeError) as e:
            raise BackupError(f"Bank-Manifest der Cloud-Sicherung ist unlesbar: {e}") from e

    def to_json(self) -> bytes:
        doc = {"version": self.VERSION,
               "files": {p: asdict(e) for p, e in sorted(self.entries.items())}}
        return json.dumps(doc, indent=1, ensure_ascii=False).encode("utf-8")

    def update(self, current: dict[str, tuple[str, int]], today: datetime.date) -> None:
        """current: relative path -> (sha256, size) of the files present now"""
        for path, (sha, size) in current.items():
            old = self.entries.get(path)
            if old is None or old.sha256 != sha:
                self.entries[path] = ManifestEntry(sha, size, today.isoformat())
            else:
                old.missing_since = None
        for path, entry in self.entries.items():
            if path not in current and entry.missing_since is None:
                entry.missing_since = today.isoformat()
