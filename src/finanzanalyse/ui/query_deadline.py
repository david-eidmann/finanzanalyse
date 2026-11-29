"""The time one request may spend in the database: its read-only connection asks expired() from SQLite's
progress handler (ReadOnlyConnection), and once it is over SQLite stops the running statement
('interrupted'); ArchiveReader then answers 503. A slow query can so hold a server thread for this long at
most, and nothing is left open behind it (the connection is closed with the request)."""
from __future__ import annotations

import time
from typing import Callable


class QueryDeadline:
    REQUEST_SECONDS = 5.0

    def __init__(self, seconds: float = REQUEST_SECONDS, clock: Callable[[], float] = time.monotonic):
        self.seconds = seconds
        self.clock = clock
        self.end = clock() + seconds

    def expired(self) -> bool:
        return self.clock() >= self.end
