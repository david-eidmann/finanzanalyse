"""Correspondents whose mails 'dokumente mailtexte' takes whatever the subject says: a list of addresses
and domains, matched against EVERY address of a mail (sender, To and Cc) - so Gunnar's own mail to a
listed correspondent counts as well as the answer.

Two lists, one format:
- regeln/mailtexte.toml [korrespondenten] adressen: generic entries that are the same for everybody
  (authorities, funding bodies) - committed;
- settings.toml [mailtexte] korrespondenten: Gunnar's personal correspondents (his engineers, craftsmen,
  advisers) - private, never in the repository. A missing table or key is an empty list.

An entry is
    'name@firma.de'    exactly this address;
    'firma.de'         every address at this domain or a sub-domain of it ('@firma.de' is the same);
    'von:name@firma.de' / 'von:firma.de'
                       sender only: counts when the address is the SENDER (From) of the mail, never when it
                       merely stands in To or Cc - for one of Gunnar's own mailboxes, whose sent mail he wants
                       but not everything it received;
    '!name@firma.de'   this address never counts as a correspondent (also '!news.firma.de'): an exception
                       inside a listed domain, e.g. its newsletter address; it wins over every entry of the list
                       (both kinds) and applies to every address of the mail ('!von:' does not exist).
Case does not matter. A wrong entry is a MailTextError naming the file and the entry."""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable

from ..mailsource.address_exclusion import AddressExclusion
from .mail_text_error import MailTextError


class CorrespondentList:
    SETTINGS_SECTION, SETTINGS_KEY = "mailtexte", "korrespondenten"
    ADDRESS = re.compile(r"[^@\s!,;<>]+@[^@\s!,;<>]+\.[^@\s!,;<>]+")
    DOMAIN = re.compile(r"[^@\s!,;<>]+\.[^@\s!,;<>]+")
    SENDER_ONLY = "von:"

    def __init__(self, entries: Iterable[str] = (), where: str = "korrespondenten"):
        self.entries: tuple[str, ...] = tuple(e.strip() for e in entries)
        include, exclude = [], []
        for entry in self.entries:
            folded = self.fold(entry)
            excepted = folded.startswith("!")
            folded = folded.lstrip("!")
            sender_only = folded.startswith(self.SENDER_ONLY)
            folded = folded.removeprefix(self.SENDER_ONLY).strip().lstrip("@")
            if not (self.ADDRESS.fullmatch(folded) or self.DOMAIN.fullmatch(folded)) or (excepted and sender_only):
                raise MailTextError(f"{where}: {entry!r} ist weder eine Adresse ('name@firma.de') noch eine Domain "
                                    "('firma.de'); 'von:' davor: nur als Absender, eine Ausnahme beginnt mit '!' "
                                    "(ohne 'von:')")
            (exclude if excepted else include).append((entry, folded, sender_only))
        self._include = tuple(include)
        self._exclude = tuple(exclude)

    @classmethod
    def from_config(cls, config) -> "CorrespondentList":
        """Gunnar's private list: settings.toml [mailtexte] korrespondenten ([] without table or key)"""
        section = config.section(cls.SETTINGS_SECTION)
        where = f"settings.toml [{cls.SETTINGS_SECTION}]"
        unknown = sorted(set(section) - {cls.SETTINGS_KEY})
        if unknown:
            raise MailTextError(f"{where}: unbekannte Schlüssel {', '.join(unknown)} (erlaubt: {cls.SETTINGS_KEY})")
        value = section.get(cls.SETTINGS_KEY, [])
        if not isinstance(value, list) or not all(isinstance(e, str) and e.strip() for e in value):
            raise MailTextError(f"{where} {cls.SETTINGS_KEY}: Liste von Texten erwartet (keine leeren), "
                                'z. B. ["name@firma.de", "firma.de"]')
        return cls(value, f"{where} {cls.SETTINGS_KEY}")

    @staticmethod
    def fold(text: str) -> str:
        return unicodedata.normalize("NFC", (text or "").strip()).casefold()

    def __bool__(self) -> bool:
        return bool(self._include)

    def match(self, addresses: Iterable[str], sender: str = "") -> tuple[str, bool] | None:
        """(the entry as written, sender-only?) of the first entry that one of the addresses (sender, To, Cc)
        hits - a sender-only entry only by the sender; an address an exception hits never counts"""
        if not self._include:
            return None
        every, senders = self._usable(addresses), self._usable([sender])
        return next(((entry, sender_only) for entry, pattern, sender_only in self._include
                     if any(self._hits(pattern, a) for a in (senders if sender_only else every))), None)

    def _usable(self, addresses: Iterable[str]) -> list[str]:
        """the bare addresses, folded, without those an exception hits"""
        folded = [found for a in addresses if a and a.strip()
                  for found in (AddressExclusion.ADDRESS.findall(self.fold(a)) or [self.fold(a)])]
        return [a for a in folded if not any(self._hits(pattern, a) for _, pattern, _ in self._exclude)]

    @staticmethod
    def _hits(pattern: str, address: str) -> bool:
        if "@" in pattern:
            return address == pattern
        domain = address.rpartition("@")[2]
        return domain == pattern or domain.endswith("." + pattern)
