"""One raw scanner feed as kept in scan/roh/<name>.json (written after the copy was verified and every page
record exists - a feed record is the proof that its feed is completely in the cache).

nr: running number in ingest order (1-based, stable, never reused) - the page reference '12.3' names it;
gescannt: ISO time the feed was scanned (from 'Scan<date>_<time>' in the name, else the file's mtime);
gesperrt: "" or the reason the feed never goes to the API; seiten: the page hashes in feed order."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, replace
from pathlib import Path

from .scan_error import ScanError
from .scan_json import ScanJson


@dataclass(frozen=True)
class FeedRecord:
    VERSION = 1
    KEYS = ("version", "nr", "sha256", "name", "datei", "gescannt", "geaendert", "aufgenommen", "gesperrt", "seiten")
    _STAMP = re.compile(r"(\d{4})-(\d{2})-(\d{2})[_ T-]?(\d{2})(\d{2})(\d{2})")

    nr: int
    sha256: str
    name: str                     # the file name it came with
    file: str                     # its name in scan/roh/
    scanned: str                  # ISO
    modified: str                 # ISO, mtime of the source
    taken: str                    # ISO date of the ingest
    blocked: str                  # "" or why it never goes to the API
    pages: tuple[str, ...]

    @property
    def page_count(self) -> int:
        return len(self.pages)

    def with_blocked(self, reason: str) -> "FeedRecord":
        return replace(self, blocked=reason)

    @classmethod
    def scanned_of(cls, name: str, mtime: float) -> str:
        """the scan time from 'Scan2026-12-02_100137.pdf', else the mtime"""
        m = cls._STAMP.search(name)
        if m:
            try:
                return dt.datetime(*map(int, m.groups())).isoformat(timespec="seconds")
            except ValueError:
                pass
        return cls.iso(mtime)

    @staticmethod
    def iso(mtime: float) -> str:
        return dt.datetime.fromtimestamp(mtime).isoformat(timespec="seconds")

    def to_dict(self) -> dict:
        return {"version": self.VERSION, "nr": self.nr, "sha256": self.sha256, "name": self.name, "datei": self.file,
                "gescannt": self.scanned, "geaendert": self.modified, "aufgenommen": self.taken,
                "gesperrt": self.blocked, "seiten": list(self.pages)}

    @classmethod
    def from_dict(cls, data: dict, where: str | Path = "Stapel") -> "FeedRecord":
        ScanJson.fields(data, cls.KEYS, str(where))
        if data["version"] != cls.VERSION:
            raise ScanError(f"{where}: version {data['version']!r} unbekannt (erwartet {cls.VERSION})")
        try:
            pages = data["seiten"]
            if not isinstance(pages, list) or not all(isinstance(p, str) and len(p) == 64 for p in pages):
                raise ValueError("seiten: Liste von Seiten-Hashes erwartet")
            if not isinstance(data["nr"], int) or data["nr"] < 1:
                raise ValueError(f"nr {data['nr']!r}: ganze Zahl >= 1 erwartet")
            texts = {k: data[k] for k in ("sha256", "name", "datei", "gescannt", "geaendert", "aufgenommen", "gesperrt")}
            for key, value in texts.items():
                if not isinstance(value, str):
                    raise ValueError(f"{key}: Text erwartet")
        except ValueError as e:
            raise ScanError(f"{where}: {e}") from None
        return cls(nr=data["nr"], sha256=data["sha256"], name=data["name"], file=data["datei"],
                   scanned=data["gescannt"], modified=data["geaendert"], taken=data["aufgenommen"],
                   blocked=data["gesperrt"], pages=tuple(pages))
