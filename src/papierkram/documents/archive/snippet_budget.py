"""Time for the excerpts of one page of hits (the local web page): once it is spent,
ArchiveRepository.fts_snippets cuts no further excerpt - the remaining hits come without one
instead of the page waiting. None (the CLI) means no limit."""
from __future__ import annotations

import time
from typing import Callable


class SnippetBudget:
    def __init__(self, seconds: float, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.end = clock() + seconds

    def spent(self) -> bool:
        return self.clock() >= self.end
