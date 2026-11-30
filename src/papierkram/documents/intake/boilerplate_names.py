"""Boilerplate by file name: the shop enclosures that need not go into the archive - terms and
conditions (AGB), cancellation notices and forms (Widerruf), return forms, privacy notices
([beipack] of regeln/archivquellen.toml). Applies to the attachments 'dokumente mails' selects and to
the files a folder walk finds ('dokumente intake <ordner>'); never to a file Gunnar names on the
command line or puts into the drop zone. Left-out files are reported as their own group, never
dropped silently; --mit-beipack takes them for one run.

Matching is by whole words, never by substring: the name (without its extension) is cut into words
at every character that is not a letter (separators, digits) and at a camel-case boundary
('OnlineAGB' -> 'Online', 'AGB'; 'AGBBasic' -> 'AGB', 'Basic'), each word folded with
TextFolding.key (NFC, casefold, ä/ö/ü/ß = ae/oe/ue/ss). A pattern is cut the same way.
- woerter: the pattern's words stand as consecutive words anywhere in the name ('agb' matches
  'PEARL_AGB.pdf', not 'Auftragbestaetigung.pdf'; 'widerrufsbelehrung' not 'Widerrufsbestaetigung');
- namen: the pattern's words are the whole name ('datenschutz' matches 'Datenschutz.pdf' and
  'Datenschutz_2024.pdf', not 'Datenschutz-Auskunft.pdf').
When in doubt a file goes in: an unknown spelling is simply not matched."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath

from ...core.text_folding import TextFolding
from .intake_error import IntakeError


@dataclass(frozen=True)
class BoilerplateNames:
    LABEL = "Beipack (AGB, Widerruf, Datenschutz)"
    FLAG = "--mit-beipack"

    words: tuple[str, ...] = ()          # [beipack] woerter: anywhere in the name, as whole words
    names: tuple[str, ...] = ()          # [beipack] namen: the whole name

    def __post_init__(self):
        for pattern in (*self.words, *self.names):
            if not self.name_words(pattern):
                raise IntakeError(f"[beipack] {pattern!r}: enthält kein Wort aus Buchstaben")

    def __bool__(self) -> bool:
        return bool(self.words or self.names)

    def match(self, file_name: str) -> str | None:
        """the first pattern the file name matches, else None"""
        found = self.name_words(PurePath(file_name or "").stem)
        if not found:
            return None
        for pattern in self.names:
            if self.name_words(pattern) == found:
                return pattern
        for pattern in self.words:
            wanted = self.name_words(pattern)
            if any(found[i:i + len(wanted)] == wanted for i in range(len(found) - len(wanted) + 1)):
                return pattern
        return None

    @staticmethod
    def name_words(text: str) -> tuple[str, ...]:
        """the folded words of a name: letter runs, split at camel-case boundaries"""
        words: list[str] = []
        current = ""
        for i, char in enumerate(text):
            if not char.isalpha():
                if current:
                    words.append(current)
                current = ""
                continue
            if current and char.isupper():
                before = text[i - 1]
                after = text[i + 1] if i + 1 < len(text) else ""
                if before.islower() or (before.isupper() and after.islower()):
                    words.append(current)
                    current = ""
            current += char
        if current:
            words.append(current)
        return tuple(TextFolding.key(w) for w in words)
