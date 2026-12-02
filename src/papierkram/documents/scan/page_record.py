"""One scanned page in the page cache (scan/seiten/<hh>/<hash>.json), keyed by its content hash
(PageHasher): where it occurs (feed sha256, 1-based page number - the same page in two feeds has two
occurrences), what the local pre-work found, the cheap check and every paid reading (last = current), and the
tie-breaks ('drittlesungen', optional: written only when there is one, so a record without keeps its old form).
A page record is saved the moment a paid answer arrives, so nothing paid is ever paid twice."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from ..documents_error import DocumentsError
from .ai.page_check import PageCheck
from .ai.page_failure import PageFailure
from .ai.page_reading import PageReading
from .ai.page_tie_break import PageTieBreak
from .ai.page_verdict import PageVerdict
from .local.local_findings import LocalFindings
from .scan_error import ScanError
from .scan_json import ScanJson


@dataclass(frozen=True)
class PageRecord:
    VERSION = 1
    KEYS = ("version", "hash", "vorkommen", "lokal", "pruefung", "lesungen")
    OPTIONAL = ("fehlversuche", "drittlesungen")

    hash: str
    occurrences: tuple[tuple[str, int], ...]
    local: LocalFindings
    check: PageCheck | None = None
    readings: tuple[PageReading, ...] = ()
    failures: tuple[PageFailure, ...] = ()       # paid calls whose answer was unusable
    tie_breaks: tuple[PageTieBreak, ...] = ()    # tie-breaks of disputed numbers (last = current)

    # the reading of record, the final class and the rotation are decided in ONE place: AI's PageVerdict
    # (reader reading, verification reading appended last, check, local findings) - these only delegate
    @property
    def reading(self) -> PageReading | None:
        """the reading of record (PageVerdict.reading), None when the page has no current reader reading"""
        return PageVerdict.reading(self)

    @property
    def raw_reading(self) -> PageReading | None:
        """the reading of record before any tie-break (PageVerdict.raw_reading - what the grouping sees)"""
        return PageVerdict.raw_reading(self)

    @property
    def kind(self) -> str:
        """the final class without manual decisions (PageVerdict.kind)"""
        return PageVerdict.kind(self)

    @property
    def rotation(self) -> int:
        """clockwise degrees that make the stored page upright (PageVerdict.rotation)"""
        return PageVerdict.rotation(self)

    @property
    def read(self) -> bool:
        """the page has a current reader reading"""
        return PageVerdict.reader(self) is not None

    def with_occurrence(self, feed_sha: str, page_no: int) -> "PageRecord":
        if (feed_sha, page_no) in self.occurrences:
            return self
        return replace(self, occurrences=self.occurrences + ((feed_sha, page_no),))

    def with_check(self, check: PageCheck) -> "PageRecord":
        return replace(self, check=check)

    def with_reading(self, reading: PageReading) -> "PageRecord":
        return replace(self, readings=self.readings + (reading,))

    def with_failure(self, failure: PageFailure) -> "PageRecord":
        return replace(self, failures=self.failures + (failure,))

    def with_tie_break(self, tie_break: PageTieBreak) -> "PageRecord":
        return replace(self, tie_breaks=self.tie_breaks + (tie_break,))

    def failures_of(self, stage: str, prompt_version: int) -> int:
        return sum(1 for f in self.failures if f.stage == stage and f.prompt_version == prompt_version)

    def to_dict(self) -> dict:
        data = {"version": self.VERSION, "hash": self.hash,
                "vorkommen": [{"feed": f, "seite": n} for f, n in self.occurrences],
                "lokal": self.local.to_dict(), "pruefung": self.check.to_dict() if self.check else None,
                "lesungen": [r.to_dict() for r in self.readings],
                "fehlversuche": [f.to_dict() for f in self.failures]}
        if self.tie_breaks:
            data["drittlesungen"] = [t.to_dict() for t in self.tie_breaks]
        return data

    @classmethod
    def from_dict(cls, data: dict, where: str | Path = "Seite") -> "PageRecord":
        ScanJson.fields(data, cls.KEYS, str(where), cls.OPTIONAL)
        if data["version"] != cls.VERSION:
            raise ScanError(f"{where}: version {data['version']!r} unbekannt (erwartet {cls.VERSION})")
        try:
            occurrences = []
            for item in data["vorkommen"]:
                ScanJson.fields(item, ("feed", "seite"), f"{where} vorkommen")
                if not isinstance(item["feed"], str) or not isinstance(item["seite"], int):
                    raise ValueError(f"vorkommen {item!r}: feed (Text) und seite (Zahl) erwartet")
                occurrences.append((item["feed"], item["seite"]))
            check = PageCheck.from_dict(data["pruefung"]) if data["pruefung"] is not None else None
            readings = tuple(PageReading.from_dict(r) for r in data["lesungen"])
            local = LocalFindings.from_dict(data["lokal"])
            failures = tuple(PageFailure.from_dict(f) for f in data.get("fehlversuche") or [])
            tie_breaks = tuple(PageTieBreak.from_dict(t) for t in data.get("drittlesungen") or [])
        except (ValueError, TypeError, KeyError, AttributeError, DocumentsError) as e:
            raise ScanError(f"{where}: {e}") from None
        if not isinstance(data["hash"], str) or len(data["hash"]) != 64:
            raise ScanError(f"{where}: hash {data['hash']!r} ist kein Seiten-Hash")
        return cls(hash=data["hash"], occurrences=tuple(occurrences), local=local, check=check, readings=readings,
                   failures=failures, tie_breaks=tie_breaks)
