"""File name of a document in akten/: JJJJ-MM-TT_<art>_<kurztitel>.<ext>
(docs/akten.md). Date = date of the document (letter date, else the day it arrived)."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from .document_kind import DocumentKind
from .title_slug import TitleSlug


@dataclass(frozen=True)
class DocumentName:
    date: dt.date
    kind: str
    title: str          # slug
    ext: str            # lower case, without dot

    _SHAPE = re.compile(r"^(?P<date>[^_]+)_(?P<kind>[^_]+)_(?P<title>[^_]+)\.(?P<ext>[^.]+)$")
    _EXT = re.compile(r"^[a-z0-9]{1,5}$")

    def __post_init__(self):
        DocumentKind.check(self.kind)
        if not TitleSlug.is_valid(self.title):
            raise ValueError(f"Kurztitel {self.title!r}: nur a-z, 0-9 und einzelne '-', höchstens "
                             f"{TitleSlug.MAX_LENGTH} Zeichen")
        if not self._EXT.match(self.ext):
            raise ValueError(f"Endung {self.ext!r}: 1-5 Kleinbuchstaben/Ziffern")

    @classmethod
    def parse(cls, file_name: str) -> "DocumentName":
        """raises ValueError with the German reason why the name violates the scheme"""
        m = cls._SHAPE.match(file_name)
        if not m:
            raise ValueError("Schema JJJJ-MM-TT_<art>_<kurztitel>.<endung> verletzt")
        try:
            date = dt.date.fromisoformat(m.group("date")) if len(m.group("date")) == 10 else None
        except ValueError:
            date = None
        if date is None:
            raise ValueError(f"{m.group('date')!r} ist kein Datum JJJJ-MM-TT")
        return cls(date, m.group("kind"), m.group("title"), m.group("ext"))

    @classmethod
    def build(cls, date: dt.date, kind: str, title: str, ext: str) -> "DocumentName":
        """from free input: the title is slugged, the extension lowered"""
        return cls(date, kind, TitleSlug.make(title), ext.lower().lstrip("."))

    @property
    def file_name(self) -> str:
        return f"{self.date.isoformat()}_{self.kind}_{self.title}.{self.ext}"

    def with_title(self, title: str) -> "DocumentName":
        return DocumentName(self.date, self.kind, title, self.ext)
