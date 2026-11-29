"""The archive for one request: a fresh read-only connection and the documents read classes on top of it,
closed when the 'with' block ends - routes build their answer inside the block and return it after, so
nothing is held between requests and no connection outlives its request (a background job opens its own).

    with ArchiveReader(data_dir) as reader:
        doc = reader.repo.find_sha(sha)

The ui reads the archive only through classes of the documents module (no SQL here).

deadline (a request): SQLite stops a statement once it is over, and a failure inside the block that came
from that stop becomes RequestError 503 - after the connection is closed. cancelled (the duplicates job):
asked the same way, so a cancel also stops a long statement."""
from __future__ import annotations

import logging
from typing import Callable

from ..core.data_dir import DataDir
from ..documents.archive.archive_repository import ArchiveRepository
from ..documents.archive.document_store import DocumentStore
from ..documents.intake.archive_cost import ArchiveCost
from ..documents.repository import DocumentRepository
from .query_deadline import QueryDeadline
from .read_only_connection import ReadOnlyConnection
from .request_error import RequestError

log = logging.getLogger("finanzanalyse.ui.reader")


class ArchiveReader:
    TOO_LONG = ("Die Anfrage dauert zu lange (mehr als {s:g} Sekunden) und wurde abgebrochen, Gunnar - bitte die "
                "Suche eingrenzen oder es gleich noch einmal versuchen.")

    def __init__(self, data_dir: DataDir, deadline: QueryDeadline | None = None,
                 cancelled: Callable[[], bool] | None = None):
        self.data_dir = data_dir
        self.deadline = deadline
        self.cancelled = cancelled
        self._connection: ReadOnlyConnection | None = None

    def __enter__(self) -> "ArchiveReader":
        stops = [f for f in (self.deadline and self.deadline.expired, self.cancelled) if f is not None]
        self._connection = ReadOnlyConnection(self.data_dir.db_path)
        if stops:
            self._connection.interrupt_when(lambda: any(f() for f in stops))
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None
        if exc is not None and self.deadline is not None and self.deadline.expired() \
                and ReadOnlyConnection.was_interrupted(exc):
            log.warning("request stopped after %g s in the database", self.deadline.seconds)
            raise RequestError(503, self.TOO_LONG.format(s=self.deadline.seconds)) from exc

    @property
    def connection(self) -> ReadOnlyConnection:
        if self._connection is None:
            raise RuntimeError("ArchiveReader used outside its 'with' block")
        return self._connection

    @property
    def repo(self) -> ArchiveRepository:
        return ArchiveRepository(self.connection)

    @property
    def store(self) -> DocumentStore:
        return DocumentStore(self.data_dir)

    @property
    def cost(self) -> ArchiveCost:
        return ArchiveCost(self.connection)

    def booking_links(self, sha256: str) -> list[dict]:
        return DocumentRepository(self.connection).links_of(sha256)
