"""Senders whose attachments 'dokumente mails' never takes: --ohne-absender TEIL (repeatable) plus
[mail] ohne_absender of regeln/archivquellen.toml (company domains - never private persons). A
pattern matches when it is part of the sender's address (casefold; NFC): 'amazon.de' matches
'rechnung@marketplace.amazon.de'. Only the address counts, never the display name."""
from __future__ import annotations

import unicodedata
from typing import Iterable


class SenderExclusion:
    def __init__(self, patterns: Iterable[str]):
        folded = (self._fold(p) for p in patterns)
        self.patterns: tuple[str, ...] = tuple(dict.fromkeys(p for p in folded if p))

    def match(self, address: str) -> str | None:
        """the first pattern contained in the address, or None"""
        folded = self._fold(address)
        if not folded:
            return None
        return next((p for p in self.patterns if p in folded), None)

    @staticmethod
    def _fold(text: str) -> str:
        return unicodedata.normalize("NFC", (text or "").strip()).casefold()

    @staticmethod
    def domain(address: str) -> str:
        """the domain part of an address (casefold), '(ohne Adresse)' without one"""
        _, at, domain = (address or "").strip().rpartition("@")
        return domain.casefold() if at and domain else "(ohne Adresse)"
