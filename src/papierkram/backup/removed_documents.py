"""The documents Gunnar removed from the archive ('papierkram dokumente entfernen --ja'), as the backup of the
mirrored tree 'dokumente' needs them: read from the removal record daten/dokumente/entfernt.toml through
the documents module's RemovalRecord (only entries that still block - a re-admitted document is backed
up again like any other file).

- purge(manifest, present): drops from the manifest every entry of a removed document - by its path
  (original and sidecar as they lay when removed) or by its content (the original's or the sidecar's
  SHA-256) - unless a file is present at that path now; returns (documents purged, blob hashes no
  remaining entry references). Only the record triggers this: a file that is merely missing keeps its
  entry (missing_since) as before.
- blocks(rel, entry): a restore must not bring this manifest entry back.

The documents module is imported only here and only when the record is read: a broken documents module
makes the record unreadable (RemovedDocumentsError via load), never the whole backup."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath

from ..core.data_dir import DataDir
from ..core.errors import BackupError
from .manifest_entry import ManifestEntry
from .tree_manifest import TreeManifest


@dataclass
class RemovedDocuments:
    TREE = "dokumente"
    RECORD_NAME = "entfernt.toml"      # documents.removal.RemovalRecord.FILE_NAME (checked in load)

    paths: dict[str, str] = field(default_factory=dict)     # tree-relative path -> removed id
    shas: dict[str, str] = field(default_factory=dict)      # original or sidecar SHA-256 -> removed id

    @classmethod
    def load(cls, data_dir: DataDir) -> "RemovedDocuments":
        """BackupError when the record cannot be read (the caller reports it and purges nothing)"""
        try:
            from ..documents.removal.removal_record import RemovalRecord
            if RemovalRecord.FILE_NAME != cls.RECORD_NAME:
                raise ValueError(f"record name {RemovalRecord.FILE_NAME!r} unexpected")
            record = RemovalRecord(data_dir)
            blocking = record.blocking().values()
        except Exception as e:      # noqa: BLE001 - any failure: nothing purged, said as a warning
            raise BackupError(f"Vermerk der entfernten Dokumente nicht lesbar ({e}) - nichts aus der Sicherung "
                              "gelöscht") from None
        result = cls()
        for entry in blocking:
            original = PurePosixPath(entry.datei)
            relative = PurePosixPath(*original.parts[1:]) if original.parts[:1] == ("dokumente",) else original
            for rel in (relative, relative.with_suffix(".md")):
                result.paths[rel.as_posix()] = entry.id
            result.shas[entry.id] = entry.id
            result.shas[entry.begleitdatei] = entry.id
        return result

    def __bool__(self) -> bool:
        return bool(self.paths or self.shas)

    def blocks(self, rel: str, entry: ManifestEntry) -> bool:
        return rel != self.RECORD_NAME and (rel in self.paths or entry.sha256 in self.shas)

    def purge(self, manifest: TreeManifest, present: set[str]) -> tuple[int, set[str]]:
        purged_ids, dropped = set(), set()
        for rel, entry in list(manifest.entries.items()):
            if rel in present or not self.blocks(rel, entry):
                continue
            purged_ids.add(self.paths.get(rel) or self.shas[entry.sha256])
            dropped.update([entry.sha256, *entry.replaced])
            del manifest.entries[rel]
        still_used = {s for e in manifest.entries.values() for s in (e.sha256, *e.replaced)}
        return len(purged_ids), dropped - still_used
