"""The original of an indexed document, located for serving (design section 3): id -> ArchiveRepository.find_sha
-> DocumentStore.original_file (resolved, inside the archive folder, never a sidecar). No file is ever opened from
a request path. Content type from a fixed table by extension; anything else goes out as
application/octet-stream attachment."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from ..documents.archive.archive_store_error import ArchiveStoreError
from .archive_reader import ArchiveReader
from .request_error import RequestError
from .response import Response

log = logging.getLogger("papierkram.ui.original")


@dataclass(frozen=True)
class OriginalFile:
    TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
             ".txt": "text/plain; charset=utf-8", ".mailtext": "text/plain; charset=utf-8"}
    DOWNLOAD = "application/octet-stream"
    UNSAFE_NAME = re.compile(r"[^A-Za-z0-9._-]")

    path: Path
    sha256: str

    @classmethod
    def locate(cls, reader: ArchiveReader, sha256: str) -> "OriginalFile":
        """RequestError 404 when the id is unknown or its index path does not lead to an original inside
        the archive (the reason goes to the log, not to the browser)"""
        doc = reader.repo.find_sha(sha256)
        if doc is None:
            raise RequestError(404, "Kein Dokument mit dieser id im Archiv.")
        try:
            return cls(reader.store.original_file(doc.path), sha256)
        except ArchiveStoreError as e:
            log.warning("original of %s refused: %s", sha256[:8], e)
            raise RequestError(404, "Das Original fehlt im Archiv - 'papierkram dokumente reindex' prüfen.") from None

    @property
    def content_type(self) -> str:
        return self.type_for(self.path.name)

    @classmethod
    def type_for(cls, file_name: str) -> str:
        """the content type an original with this name is served as"""
        return cls.TYPES.get(Path(file_name).suffix.lower(), cls.DOWNLOAD)

    @classmethod
    def is_inline(cls, file_name: str) -> bool:
        """may the browser show an original with this name inline? Only the allow-list TYPES (html, svg, xml ...
        could execute): everything else is a download, whatever the file types table says"""
        return Path(file_name).suffix.lower() in cls.TYPES

    @property
    def download_name(self) -> str:
        return self.UNSAFE_NAME.sub("_", self.path.name) or "original"

    def response(self) -> Response:
        """read the bytes (after the request's database connection is closed)"""
        try:
            body = self.path.read_bytes()
        except OSError as e:
            log.warning("original %s not readable: %s", self.sha256[:8], e)
            raise RequestError(404, "Das Original lässt sich nicht lesen.") from None
        disposition = "inline" if self.content_type != self.DOWNLOAD else "attachment"
        return Response(200, body, self.content_type, "original",
                        (("Content-Disposition", f'{disposition}; filename="{self.download_name}"'),))
