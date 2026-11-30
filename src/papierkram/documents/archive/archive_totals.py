"""The headline numbers of the archive (ArchiveStatistics.totals): papers (main documents and documents
on their own), files (every indexed document), versions (valid ones), pages (of the papers' main files;
unknown counts 0), files transcribed by the API and locally, and the API tokens of the index (the cost
estimate stays ArchiveCost)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ArchiveTotals:
    papers: int
    files: int
    versions: int
    pages: int
    api_files: int
    local_files: int
    input_tokens: int
    output_tokens: int
