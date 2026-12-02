"""One [[schaetzung]] rule of regeln/einstufung.toml: criteria on the tags, the sender and the title of a
document (each a list; a criterion hits when any of its entries hits, all given criteria must hit) and what
it sets (wichtigkeit and/or kategorie 'haupt/unter'). Tags compare by TagKey (case and umlauts do not
count), sender and title by folded substring (core TextFolding)."""
from __future__ import annotations

from dataclasses import dataclass

from ...core.text_folding import TextFolding
from ..archive.tag_key import TagKey


@dataclass(frozen=True)
class EstimateRule:
    tags: tuple[str, ...] = ()           # TagKey values
    senders: tuple[str, ...] = ()        # folded parts
    titles: tuple[str, ...] = ()         # folded parts
    wichtigkeit: int | None = None
    kategorie: str = ""                  # main key
    unterkategorie: str = ""             # sub key

    def matches(self, tag_keys: frozenset[str], sender: str, title: str) -> bool:
        if self.tags and not any(t in tag_keys for t in self.tags):
            return False
        if self.senders and not self._contains(sender, self.senders):
            return False
        if self.titles and not self._contains(title, self.titles):
            return False
        return bool(self.tags or self.senders or self.titles)

    @staticmethod
    def _contains(text: str, parts: tuple[str, ...]) -> bool:
        folded = TextFolding.fold(text or "").casefold()
        return any(p in folded for p in parts)

    @staticmethod
    def fold(text: str) -> str:
        return TextFolding.fold(text).casefold().strip()

    @staticmethod
    def tag_key(tag: str) -> str:
        return TagKey.of(tag)
