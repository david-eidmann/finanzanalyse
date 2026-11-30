"""Gunnar's private name list: papers of his family (and other third persons) stay local - never to the
API. The one place that holds the list and decides a hit (NamePattern: whole words, folded, * ?); used
by the intake (file names of every source: IntakeSource.private_name) and by 'dokumente mailtexte'
(the text of a conversation: ConversationNames).

The list lives in Gunnar's settings.toml, not in the committed rules folder (names of family members do
not belong in the repository):

    [privat]
    nur_lokal = ["Vorname1", "Vorname2"]      # first names (or full names) of the family
    familienname = "Nachname"                 # optional: makes a hit certain without asking the API

A missing table or key is an empty list / no family name; another key in [privat] or a value of the
wrong type is a DocumentsError. Command-line patterns ('dokumente mailtexte --ohne-inhalt') come on top
with origin 'aufruf'.

file_name_hit(): the name without its extension, '_', '-', '.' and digits read as word breaks
('Tom_2024-03.pdf' hits 'Tom'; 'Atomstrom.pdf' does not) - a hit is always local, nothing is asked.
find() (the text of a mail conversation): a hit is CERTAIN when the pattern holds the family name
itself or stands next to it ('Vorname Nachname', 'Nachname, Vorname', also 'vorname.nachname@…' in an
address); else it is AMBIGUOUS and carries the excerpts around the hits (NameExcerpts) for a
classification call. The CONTENT of a document file is never checked against the list - a scan cannot
be read, and Gunnar's own papers name his family all the time."""
from __future__ import annotations

import re
from pathlib import PurePath
from typing import Iterable

from ..core.text_folding import TextFolding
from .documents_error import DocumentsError
from .name_excerpts import NameExcerpts
from .name_finding import NameFinding
from .name_pattern import NamePattern


class PrivateNames:
    SECTION, KEY, FAMILY_KEY = "privat", "nur_lokal", "familienname"
    SETTINGS, CALL = "einstellungen", "aufruf"

    def __init__(self, settings_patterns: Iterable[str] = (), call_patterns: Iterable[str] = (),
                 family_name: str = ""):
        found = [NamePattern.of(p, self.SETTINGS) for p in settings_patterns]
        found += [NamePattern.of(p, self.CALL) for p in call_patterns if p and p.strip()]
        self.patterns: tuple[NamePattern, ...] = tuple(found)
        self.family_name = (family_name or "").strip()
        family = NamePattern.of(self.family_name, self.SETTINGS) if self.family_name else None
        # per pattern: (its certain forms, holds the family name itself)
        self._certain = {p: (self._forms(p.written), family is not None and family.hits(TextFolding.key(p.written)))
                         for p in self.patterns}

    def _forms(self, written: str) -> tuple[NamePattern, ...]:
        if not self.family_name:
            return ()
        return (NamePattern.of(f"{written} {self.family_name}", self.SETTINGS),
                NamePattern.of(f"{self.family_name} {written}", self.SETTINGS))   # also 'Nachname, Vorname'

    @classmethod
    def from_config(cls, config, call_patterns: Iterable[str] = ()) -> "PrivateNames":
        patterns, family = cls.settings(config.section(cls.SECTION))
        return cls(patterns, call_patterns, family)

    @classmethod
    def settings(cls, section: dict) -> tuple[tuple[str, ...], str]:
        where = f"settings.toml [{cls.SECTION}]"
        unknown = sorted(set(section) - {cls.KEY, cls.FAMILY_KEY})
        if unknown:
            raise DocumentsError(f"{where}: unbekannte Schlüssel {', '.join(unknown)} "
                                 f"(erlaubt: {cls.KEY}, {cls.FAMILY_KEY})")
        value = section.get(cls.KEY, [])
        if not isinstance(value, list) or not all(isinstance(p, str) and p.strip() for p in value):
            raise DocumentsError(f"{where} {cls.KEY}: Liste von Texten erwartet (keine leeren), "
                                 'z. B. ["Vorname"]')
        family = section.get(cls.FAMILY_KEY, "")
        if not isinstance(family, str):
            raise DocumentsError(f'{where} {cls.FAMILY_KEY}: Text erwartet, z. B. "Nachname"')
        return tuple(p.strip() for p in value), family.strip()

    def __bool__(self) -> bool:
        return bool(self.patterns)

    @property
    def signature(self) -> str:
        """the list as it decides (for remembering verdicts: another list asks again)"""
        return "\n".join([self.family_name.casefold(), *sorted(p.written.casefold() for p in self.patterns)])

    def find(self, texts: Iterable[str]) -> NameFinding | None:
        """certain or ambiguous hit in the texts (see the module docstring); None without a hit"""
        if not self.patterns:
            return None
        texts = [t or "" for t in texts]
        folded = TextFolding.key("\n".join(texts))
        hits = [p for p in self.patterns if p.hits(folded)]
        if not hits:
            return None
        for pattern in hits:
            forms, itself = self._certain[pattern]
            if itself or any(f.hits(folded) for f in forms):
                return NameFinding(pattern, certain=True)
        return NameFinding(hits[0], certain=False, first_names=tuple(p.written for p in hits),
                           excerpts=NameExcerpts.of(texts, hits))

    def file_name_hit(self, *names: str) -> NamePattern | None:
        """the first pattern that hits one of the file names (without extension; _ - . digits are breaks)"""
        if not self.patterns:
            return None
        stems = [PurePath(n.replace("\\", "/")).stem if "." in n else n for n in names if n]
        folded = re.sub(r"[\d_.\-]+", " ", TextFolding.key("\n".join(stems)))
        return next((p for p in self.patterns if p.hits(folded)), None)
