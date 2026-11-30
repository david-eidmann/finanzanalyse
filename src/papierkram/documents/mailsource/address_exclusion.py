"""Mailboxes whose mails are not Gunnar's paperwork at all: [mail] ohne_adresse of
regeln/archivquellen.toml (shared company mailboxes). A mail that such an address sent OR received
(any recipient) is taken by no mail command of the archive - not its attachments ('dokumente mails'),
not its text ('dokumente mailtexte'), not with --lokal either.

A pattern is a whole address and matches an address equal to it (casefold; NFC) - never a part of
one: 'it@example.org' does not match 'audit@example.org'. The addresses of a mail are those the mail
index gives for it - sender, To and Cc (MailRepository.addresses_by_key / MailCatalogEntry.addresses,
one definition for every command that asks, also 'dokumente entfernen')."""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable


class AddressExclusion:
    ADDRESS = re.compile(r"[^\s<>,;:\"'()\[\]]+@[^\s<>,;:\"'()\[\]]+")     # an address inside a header text

    def __init__(self, patterns: Iterable[str]):
        folded = (self._fold(p) for p in patterns)
        self.patterns: tuple[str, ...] = tuple(dict.fromkeys(p for p in folded if p))

    def match(self, addresses: Iterable[str]) -> str | None:
        """the first pattern that is one of these addresses of one mail (sender, recipients), or None"""
        if not self.patterns:
            return None
        found = {self._fold(a) for a in addresses}
        return next((p for p in self.patterns if p in found), None)

    @staticmethod
    def _fold(text: str) -> str:
        return unicodedata.normalize("NFC", (text or "").strip().strip(".")).casefold()
