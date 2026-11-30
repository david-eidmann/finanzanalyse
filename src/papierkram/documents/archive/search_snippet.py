"""The excerpt of one full-text hit (FoldedSnippet): text with the highlights as [ ] (the CLI), and the
same as (text, highlighted) pieces without markup (the local web page)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SearchSnippet:
    text: str
    parts: tuple[tuple[str, bool], ...] = ()
