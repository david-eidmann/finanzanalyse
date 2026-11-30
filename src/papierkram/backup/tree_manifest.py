"""The manifest of one mirrored tree in the cloud (MirroredTree): relative path ('/'-separated)
-> sha256, size, first backed up. It only grows: a file deleted locally keeps its entry (marked
with missing_since), so a restore can still bring it back, and a file whose content changed keeps
the SHA-256 of its earlier contents (replaced) - their copies stay in the cloud. Whether a change
is worth a warning is the tree's business (immutable), not the manifest's. Stored encrypted as
JSON; the format is the same for every tree (bank_manifest.json.age has always had it).

age encrypts to a public key, so whoever can write to the cloud folder can forge a manifest:
paths and hashes are validated when it is read (relative, no '..', no drive, hashes are hex)."""
from __future__ import annotations

import datetime
import json
import re
from dataclasses import asdict

from ..core.errors import BackupError
from .manifest_entry import ManifestEntry


class TreeManifest:
    VERSION = 1
    _SHA256 = re.compile(r"^[0-9a-f]{64}$")
    _FORBIDDEN = re.compile(r'[\\:*?"<>|\x00-\x1f]')

    def __init__(self, entries: dict[str, ManifestEntry] | None = None):
        self.entries: dict[str, ManifestEntry] = dict(entries or {})

    @classmethod
    def from_json(cls, data: bytes, label: str = "Manifest") -> "TreeManifest":
        """label names the file in the error (e.g. 'bank_manifest.json.age')"""
        try:
            doc = json.loads(data.decode("utf-8"))
            if doc.get("version") != cls.VERSION:
                raise ValueError(f"unknown version {doc.get('version')!r}")
            entries = {path: ManifestEntry(**e) for path, e in doc["files"].items()}
            for path, entry in entries.items():
                cls._check(path, entry)
            return cls(entries)
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise BackupError(f"{label} der Cloud-Sicherung ist unlesbar: {e}") from e

    @classmethod
    def _check(cls, path: str, entry: ManifestEntry) -> None:
        if (not isinstance(path, str) or not path or cls._FORBIDDEN.search(path)
                or any(part in ("", ".", "..") for part in path.split("/"))):
            raise ValueError(f"unsafe path {path!r}")
        if not isinstance(entry.replaced, list):
            raise ValueError(f"{path}: replaced is no list")
        for sha in [entry.sha256, *entry.replaced]:
            if not isinstance(sha, str) or not cls._SHA256.match(sha):
                raise ValueError(f"{path}: {sha!r} is no SHA-256")

    def to_json(self) -> bytes:
        doc = {"version": self.VERSION,
               "files": {p: asdict(e) for p, e in sorted(self.entries.items())}}
        return json.dumps(doc, indent=1, ensure_ascii=False).encode("utf-8")

    def update(self, current: dict[str, tuple[str, int]], today: datetime.date) -> list[str]:
        """current: relative path -> (sha256, size) of the files present now; returns the paths
        whose content differs from the one backed up before"""
        changed = []
        for path, (sha, size) in current.items():
            old = self.entries.get(path)
            if old is None:
                self.entries[path] = ManifestEntry(sha, size, today.isoformat())
            elif old.sha256 != sha:
                history = [s for s in [*old.replaced, old.sha256] if s != sha]
                self.entries[path] = ManifestEntry(sha, size, today.isoformat(), replaced=history)
                changed.append(path)
            else:
                old.missing_since = None
        for path, entry in self.entries.items():
            if path not in current and entry.missing_since is None:
                entry.missing_since = today.isoformat()
        return changed
