"""What the routes share for the lifetime of one 'papierkram ui' start: the data dir (each request opens its own
ArchiveReader on it), the index state found at the start, the tag catalogue loader (called per request, so an
edit of regeln/tags.toml shows on the next request), the clock (tests fix it), the provider of 'Nicht
aufgenommen' and the one duplicates job. Never a database connection - nothing is held between requests.

query_seconds: the database time of one request (QueryDeadline, then 503). snippet_seconds: until then
(counted from the start of the request's reading) a page of search hits starts cutting excerpts; the hits
after it come without one - well before query_seconds, so a slow excerpt costs the excerpt, not the page."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Callable

from ..core.data_dir import DataDir
from ..documents.classification.classification_rules import ClassificationRules
from ..documents.archive.tag_catalog import TagCatalog
from .archive_reader import ArchiveReader
from .duplicates_job import DuplicatesJob
from .index_state import IndexState
from .not_filed_sources import NotFiledSources
from .query_deadline import QueryDeadline


@dataclass(frozen=True)
class UiServices:
    data_dir: DataDir
    index_state: IndexState
    catalog: Callable[[], TagCatalog]
    today: Callable[[], dt.date] = dt.date.today
    not_filed: NotFiledSources = field(default_factory=NotFiledSources)
    duplicates: DuplicatesJob | None = None
    query_seconds: float = QueryDeadline.REQUEST_SECONDS
    snippet_seconds: float = 3.0
    classification: Callable[[], ClassificationRules] | None = None

    def __post_init__(self):
        if self.duplicates is None:
            object.__setattr__(self, "duplicates", DuplicatesJob(self.data_dir))

    def rules(self) -> ClassificationRules | None:
        """the classification catalogue (regeln/einstufung.toml, read per request like the tag catalogue); None
        when the site was built without one - the category titles are then missing, the keys still work"""
        return None if self.classification is None else self.classification()

    def reader(self) -> ArchiveReader:
        """the archive for one request, with its deadline"""
        return ArchiveReader(self.data_dir, QueryDeadline(self.query_seconds))
