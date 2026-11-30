"""The name of an original in the store: '<datum>_<slug>_<hash8>.<ext>' in the folder '<jahr>'
(design section 1). Assigned once at intake and never changed."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from ..title_slug import TitleSlug
from .archive_store_error import ArchiveStoreError


@dataclass(frozen=True)
class StoredName:
    PATTERN = re.compile(r"^(\d{4}-\d{2}-\d{2})_([a-z0-9]+(?:-[a-z0-9]+)*)_([0-9a-f]{8})\.([a-z0-9]+)$")
    SIDECAR_EXT = "md"

    date: dt.date
    slug: str
    hash8: str
    ext: str

    @classmethod
    def build(cls, date: dt.date, slug: str, sha256: str, ext: str) -> "StoredName":
        ext = ext.lower().lstrip(".")
        if not TitleSlug.is_valid(slug):
            raise ArchiveStoreError(f"Kurzname {slug!r}: nur a-z, 0-9 und '-', höchstens {TitleSlug.MAX_LENGTH} Zeichen")
        if not re.fullmatch(r"[0-9a-f]{64}", sha256 or ""):
            raise ArchiveStoreError(f"SHA-256 {sha256!r}: 64 Hex-Zeichen erwartet")
        if not re.fullmatch(r"[a-z0-9]+", ext):
            raise ArchiveStoreError(f"Dateiendung {ext!r}: nur Buchstaben und Ziffern")
        if ext == cls.SIDECAR_EXT:
            raise ArchiveStoreError("Ein Original mit der Endung .md ist nicht erlaubt (die Begleitdatei hieße genauso)")
        return cls(date, slug, sha256[:8], ext)

    @classmethod
    def parse(cls, file_name: str) -> "StoredName | None":
        match = cls.PATTERN.match(file_name)
        if match is None:
            return None
        try:
            date = dt.date.fromisoformat(match.group(1))
        except ValueError:
            return None
        return cls(date, match.group(2), match.group(3), match.group(4))

    @property
    def stem(self) -> str:
        return f"{self.date.isoformat()}_{self.slug}_{self.hash8}"

    @property
    def file_name(self) -> str:
        return f"{self.stem}.{self.ext}"

    @property
    def sidecar_name(self) -> str:
        return f"{self.stem}.{self.SIDECAR_EXT}"

    @property
    def year(self) -> str:
        return f"{self.date.year:04d}"

    @property
    def is_sidecar(self) -> bool:
        return self.ext == self.SIDECAR_EXT
