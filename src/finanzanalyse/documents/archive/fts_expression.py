"""Free words -> a safe SQLite FTS5 expression for document_fts: every word quoted (so 'K-000123'
or 'DA-X' cannot break the query), joined with AND (all words) or OR (any word), optionally as
prefixes. A word typed with a trailing * is always a prefix."""
from __future__ import annotations

from ..documents_error import DocumentsError


class FtsExpression:
    @staticmethod
    def words(text: str) -> list[str]:
        return [w for w in (part.replace('"', "") for part in text.split()) if w.rstrip("*")]

    @classmethod
    def all_of(cls, text: str, prefix: bool = False) -> str:
        return cls._join(text, " AND ", prefix=prefix)

    @classmethod
    def any_phrase(cls, phrases: list[str]) -> str:
        """'(a* AND b*) OR (c*)': one of the phrases with all its words, as prefixes"""
        usable = [p for p in phrases if cls.words(p)]
        if not usable:
            raise DocumentsError(f"Suchtext {' '.join(phrases)!r} enthält keine Wörter")
        return " OR ".join(f"({cls.all_of(p, prefix=True)})" for p in usable)

    @classmethod
    def any_of(cls, text: str, prefix: bool = True) -> str:
        return cls._join(text, " OR ", prefix=prefix)

    @classmethod
    def _join(cls, text: str, op: str, prefix: bool) -> str:
        terms = []
        for word in cls.words(text):
            star = prefix or word.endswith("*")
            terms.append(f'"{word.rstrip("*")}"' + ("*" if star else ""))
        if not terms:
            raise DocumentsError(f"Suchtext {text!r} enthält keine Wörter")
        return op.join(terms)
