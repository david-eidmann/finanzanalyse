"""Free words -> a safe SQLite FTS5 expression for document_fts: every word quoted (so 'K-000123'
or 'DA-X' cannot break the query), joined with AND (all words) or OR (any word), optionally as
prefixes. A word typed with a trailing * is always a prefix. A word that TextFolding changes is
asked for as typed or folded (the index holds a folded copy of every text, column 'folded').

A search uses at most MAX_WORDS distinct words; a repeated word counts once (case does not matter).
Both limits protect the excerpts: SQLite's snippet() scores every hit of every searched word against
all others, so its time grows with the square of the hits - one word typed 50 times multiplied a
crafted transcript's excerpt from 2 seconds to hours (ArchiveRepository.fts_snippets has the
per-document guard, SnippetCost)."""
from __future__ import annotations

import re

from ...core.text_folding import TextFolding
from ..documents_error import DocumentsError


class FtsExpression:
    MAX_WORDS = 12
    _TERM = re.compile(r'"([^"]*)"(\*?)')     # one term as _join writes it (a word never contains '"')

    @classmethod
    def words(cls, text: str) -> list[str]:
        """the distinct words of text in typed order (the first spelling of a repeated word is kept)"""
        found: dict[str, str] = {}
        for word in (part.replace('"', "") for part in text.split()):
            if word.rstrip("*"):
                found.setdefault(word.lower(), word)
        if len(found) > cls.MAX_WORDS:
            raise DocumentsError(f"Gunnar, eine Suche kann höchstens {cls.MAX_WORDS} verschiedene Wörter haben "
                                 f"(gegeben: {len(found)}) - bitte weniger Suchwörter angeben")
        return list(found.values())

    @classmethod
    def terms(cls, expression: str) -> list[tuple[str, bool]]:
        """the terms of an expression built here, as (word, prefix) - what a match can hit"""
        return [(m.group(1), bool(m.group(2))) for m in cls._TERM.finditer(expression)]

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
            star = "*" if prefix or word.endswith("*") else ""
            word = word.rstrip("*")
            folded = TextFolding.fold(word)
            if folded.lower() == word.lower():   # not casefold: that already turns ß into ss
                terms.append(f'"{word}"{star}')
            else:   # as typed and folded: 'müller' finds 'Müller' and (in the folded column) 'Mueller'
                terms.append(f'("{word}"{star} OR "{folded}"{star})')
        if not terms:
            raise DocumentsError(f"Suchtext {text!r} enthält keine Wörter")
        return op.join(terms)
