"""Everything a stage of 'scan lauf' gets: the app context, the store, the settings, the options, the progress
line writer (None: quiet) and the feeds collected for this run. A stage is built as Stage(run_context) and
has `name` and `run(report)` (ScanRun)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .feed_source import FeedSource
from .scan_run_options import ScanRunOptions
from .scan_settings import ScanSettings
from .scan_store import ScanStore


@dataclass
class ScanRunContext:
    ctx: object
    store: ScanStore
    settings: ScanSettings
    options: ScanRunOptions
    progress: Callable[[str], None] | None = None
    sources: list[FeedSource] = field(default_factory=list)

    def say(self, text: str) -> None:
        if self.progress is not None:
            self.progress(text)
