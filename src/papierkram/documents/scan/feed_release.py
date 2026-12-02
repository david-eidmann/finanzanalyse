"""The last step for a feed of the quick inbox: it leaves the inbox only after its copy in scan/roh/ was
re-hashed against the source's sha256 and its feed record (written last by ScanStore.ingest) holds that sha.
The same release rule as the intake (SourceRelease): nothing outside the inboxes is ever deleted
(SourceLocation.in_inbox, by folder identity, fail closed), and a source that changed since it was hashed stays.
An explicit path (remove_after False) always stays."""
from __future__ import annotations

import logging

from ...core.file_hash import FileHash
from ..intake.source_location import SourceLocation
from .feed_source import FeedSource
from .scan_error import ScanError
from .scan_store import ScanStore

log = logging.getLogger("papierkram.documents.scan")


class FeedRelease:
    def __init__(self, store: ScanStore, location: SourceLocation):
        self.store = store
        self.location = location

    def release(self, source: FeedSource) -> bool:
        """True when the source was removed; False when it stays by design (explicit path)"""
        if not source.remove_after:
            return False
        keep = "die Datei bleibt im Eingang"
        if not self.location.in_inbox(source.path):
            raise ScanError(f"{source.shown}: liegt nicht im Eingang - wird nicht gelöscht")
        feed = self.store.feed_by_sha(source.sha256)
        if feed is None:
            raise ScanError(f"{source.shown}: kein Stapel-Eintrag im Cache - {keep}")
        raw = self.store.raw_path(feed)
        if not raw.is_file() or FileHash.sha256(raw) != source.sha256:
            raise ScanError(f"{source.shown}: die Kopie {raw} fehlt oder weicht ab - {keep}")
        if FileHash.sha256(source.path) != source.sha256:
            raise ScanError(f"{source.shown}: hat sich während des Laufs geändert - {keep}")
        source.path.unlink()
        log.info("removed %s (kept as %s)", source.path, raw)
        return True
