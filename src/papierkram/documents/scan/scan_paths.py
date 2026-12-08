"""Where the scan pipeline keeps its files below the data directory (docs: design of 'Scan-Stapel'):

    scan/roh/<name>.pdf + <name>.json   raw feed (byte-identical) and its FeedRecord
    scan/seiten/<hh>/<hash>.json        PageRecord (hh = first two hex characters of the page hash)
    scan/stapel.json                    the plan (grouping)
    scan/fenster/  scan/koepfe/         cached grouping windows and header results
    scan/kosten.jsonl                   ledger of every paid call
    scan/batch.json                     the batch book (open Message Batches, documents/batch/BatchBook)
    scan/batch/<key>.json               batch inbox: fetched answers until a stage booked them (BatchInbox)
    scan/ablage/                        staging of assembled PDFs
    scan/pruefung.html                  review page
    scan/anmerkungen.json               Gunnar's marks read from the review page (AnnotationStore)
Only paths are computed here; nothing is read or created."""
from __future__ import annotations

from pathlib import Path

from ...core.data_dir import DataDir


class ScanPaths:
    DIR = "scan"

    def __init__(self, data_dir):
        """data_dir: a DataDir (its .root) or a plain path of the data directory"""
        root = data_dir.root if isinstance(data_dir, DataDir) else Path(data_dir)
        self.root = root / self.DIR
        self.raw = self.root / "roh"
        self.pages = self.root / "seiten"
        self.plan_file = self.root / "stapel.json"
        self.windows = self.root / "fenster"
        self.headers = self.root / "koepfe"
        self.ledger = self.root / "kosten.jsonl"
        self.batch_file = self.root / "batch.json"
        self.batch_inbox = self.root / "batch"
        self.staging = self.root / "ablage"
        self.review_file = self.root / "pruefung.html"
        self.annotations_file = self.root / "anmerkungen.json"

    def page_file(self, page_hash: str) -> Path:
        return self.pages / page_hash[:2] / f"{page_hash}.json"

    def feed_file(self, raw_name: str) -> Path:
        """the FeedRecord next to the raw feed roh/<name>.pdf"""
        return self.raw / f"{Path(raw_name).stem}.json"
