"""Which source's field content a booking carries: the higher rank wins (docs/banking.md).
Order: kind of source (manual > CSV > PDF, by importer), then the newer file (later period end,
later export), then the file hash - a total order, so the result does not depend on the order
in which files are imported."""
from __future__ import annotations

from typing import Mapping

from .importer_catalog import ImporterCatalog


class ContentRank:
    MANUAL = 1000

    def __init__(self, catalog: ImporterCatalog):
        self.catalog = catalog

    def of_file(self, format_id: str, period_end: str | None, exported_at: str | None, sha256: str) -> tuple:
        return (self.catalog.content_rank(format_id), period_end or "", exported_at or "", sha256)

    def of_booking(self, row: Mapping) -> tuple:
        """row with source, file_format, file_period_end, file_exported_at, file_sha256"""
        if row["file_sha256"] is None:  # manual (or FinTS without file): never replaced by a file
            return (self.MANUAL, "", "", "")
        return self.of_file(row["file_format"], row["file_period_end"], row["file_exported_at"], row["file_sha256"])
