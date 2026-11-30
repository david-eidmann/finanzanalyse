"""The last step for a source that leaves its place (drop zone, mail extract, --verschieben): it is
deleted only after the stored original was re-hashed against the id, the sidecar was read back
with that id and the index holds the document. Anything else raises IntakeError and the source
stays - the next run finds the document in the archive and tries again. A source that is the
stored original itself (same file, by file identity - not by name) is never deleted.

Nothing outside daten/inbox/ and the quick inbox (core/quick_inbox.py) is ever deleted unless the
caller asked for exactly that
(IntakeSource.explicit_move: 'akten add --verschieben'): a source outside the inbox stays untouched
whatever remove_after says (SourceLocation.in_inbox, by folder identity, fail closed).

A ZIP archive is never stored itself: release_container deletes it under the same rules once every
member is settled (Intake decides that, ZipContainer.releasable)."""
from __future__ import annotations

import logging
import os

from ...core.file_hash import FileHash
from ..archive.archive_repository import ArchiveRepository
from ..archive.sidecar import Sidecar
from ..archive.sidecar_error import SidecarError
from ..archive.stored_document import StoredDocument
from .intake_error import IntakeError
from .intake_source import IntakeSource
from .source_location import SourceLocation

log = logging.getLogger("papierkram.documents.intake")


class SourceRelease:
    def __init__(self, repo: ArchiveRepository, location: SourceLocation):
        self.repo = repo
        self.location = location

    def verify(self, source: IntakeSource, doc: StoredDocument, sha256: str) -> None:
        name = source.path.name
        keep = "die Quelle bleibt liegen"
        if not doc.original_path.is_file() or FileHash.sha256(doc.original_path) != sha256:
            raise IntakeError(f"{name}: das Original im Archiv ({doc.index_path}) fehlt oder weicht ab - {keep}")
        try:
            again = Sidecar.read(doc.sidecar_path)
        except SidecarError as e:
            raise IntakeError(f"{name}: Begleitdatei im Archiv nicht lesbar ({e}) - {keep}") from None
        if again.header.id != sha256:
            raise IntakeError(f"{name}: Begleitdatei {doc.sidecar_path.name} hat eine andere id - {keep}")
        indexed = self.repo.find_sha(sha256)
        if indexed is None or indexed.path != doc.index_path:
            raise IntakeError(f"{name}: steht nicht im Dokumentenindex - {keep}")

    def release(self, source: IntakeSource, doc: StoredDocument, sha256: str) -> bool:
        """True when the source was removed; False when it stays by design (copy, takeover)"""
        if not source.remove_after:
            return False
        if not source.explicit_move and not self.location.in_inbox(source.path):
            raise IntakeError(f"{source.path.name}: liegt nicht im Eingang daten/inbox/ - wird nicht gelöscht "
                              "(abgelegt ist sie)")
        self.verify(source, doc, sha256)
        if FileHash.sha256(source.path) != sha256:
            raise IntakeError(f"{source.path.name}: hat sich während der Ablage geändert - die Quelle bleibt liegen")
        if self._same_file(source.path, doc.original_path):
            log.warning("%s is the archived original itself - not removed", source.path)
            return False
        source.path.unlink()
        if source.mail_item is not None:
            source.mail_item.remove()
        log.info("removed %s (stored as %s)", source.path, doc.index_path)
        return True

    def release_container(self, source: IntakeSource, sha256: str) -> bool:
        """a ZIP archive whose every member ended archived, known or left out on purpose (ZipContainer.
        releasable): deleted like a stored source - only when it leaves its place (remove_after), only
        below daten/inbox/ unless explicit_move, and only with the bytes it had when it was unpacked
        (sha256); its mail JSON goes with it. True when removed; otherwise it stays (IntakeError: why)"""
        if not source.remove_after:
            return False
        if not source.explicit_move and not self.location.in_inbox(source.path):
            raise IntakeError(f"{source.path.name}: liegt nicht im Eingang daten/inbox/ - wird nicht gelöscht")
        if FileHash.sha256(source.path) != sha256:
            raise IntakeError(f"{source.path.name}: hat sich während des Laufs geändert - das Archiv bleibt liegen")
        source.path.unlink()
        if source.mail_item is not None:
            source.mail_item.remove()
        log.info("removed ZIP archive %s (every member archived or left out)", source.path)
        return True

    @staticmethod
    def _same_file(a, b) -> bool:
        try:
            return os.path.samefile(a, b)
        except OSError:
            return False
