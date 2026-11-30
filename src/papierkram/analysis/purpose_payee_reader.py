"""Reads the payee's name from the purpose of bookings whose statement has no name field.

The PDF statements of the giro (2019-02..2022-08, credits until 2024-02) print the payee at the start
of the purpose text, run on into the purpose without a separator; the importer cannot fill
counterparty_name. Only bookings without a name and without a real IBAN whose booking text is one of a
payee (direct debit, transfer, card payment, salary, standing order) are read - fees, interest,
statements and cash stay the bank's own bookings. Rules, first match decides:
  known      the purpose starts with the (normalised, blank-insensitive) name of a payee that other
             bookings carry in their name field - the longest such name, at least MIN_KNOWN_LETTERS
             letters, ending at a word boundary of the purpose. PDF line wraps put stray blanks into
             words ('Gross-Ums tadt'): blanks are ignored while comparing.
  delimiter  the layout separates the name: card payment 'Händler//Ort', a terminal id after the
             merchant ('<Händler> 1234… ELV…'), '<Arbeitgeber> Lohn/Gehalt …', or a company name
             ending in an unambiguous legal form among the first words ('<Firma> GmbH …').
  head       at least MIN_HEAD_BOOKINGS unread bookings start with the same two words: their longest
             common start (normalised words) is the name - it keeps a payee together even where it runs
             on into the purpose.
Everything else stays unread (None). Deterministic: the result depends only on the set of bookings."""
from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable

from .booking import Booking
from .name_normalizer import NameNormalizer
from .purpose_name import PurposeName

_PAYEE_TEXT = re.compile(r"lastschrift|kartenz|berweisung|gutschrift|lohngehalt|dauerauftrag|drittdst")
_REAL_IBAN = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$")
_DELIMITERS = (
    (re.compile(r"\s*//"), "vor '//' (Kartenzahlung: Händler//Ort)"),
    (re.compile(r"\s+(?:\d+\s+)?(?:ELV\s?\d|EL\+|KARTE\d)"), "vor der Terminal-Kennung der Kartenzahlung"),
    (re.compile(r"\s+Lohn\s*[/,]?\s*Gehalt\b", re.IGNORECASE), "vor 'Lohn/Gehalt'"),
)


class PurposePayeeReader:
    MIN_KNOWN_LETTERS = 5        # a shorter known name ('Otto', 'Bahn') could capture foreign purposes
    MAX_NAME_WORDS = 6           # a name read from the purpose has at most this many words
    MAX_SCAN_WORDS = 12          # stray blanks split words: compare this many purpose words at most
    MIN_HEAD_BOOKINGS = 3
    HEAD_WORDS = 2

    def __init__(self, bookings: Iterable[Booking], normalizer: NameNormalizer):
        self.normalizer = normalizer
        bookings = list(bookings)
        spellings: dict[str, Counter] = defaultdict(Counter)
        for b in bookings:
            if b.counterparty_name and b.counterparty_name.strip():
                compact = normalizer.normalize(b.counterparty_name).replace(" ", "")
                if sum(c.isalpha() for c in compact) >= self.MIN_KNOWN_LETTERS:
                    spellings[compact][b.counterparty_name.strip()] += 1
        self._known = {compact: min(c.items(), key=lambda item: (-item[1], item[0]))[0]
                       for compact, c in spellings.items()}
        self._heads = self._common_heads(b for b in bookings if self.readable(b))

    @staticmethod
    def readable(b: Booking) -> bool:
        """no name, no real IBAN, a payee's booking text and a purpose to read"""
        return (not (b.counterparty_name or "").strip() and not _REAL_IBAN.match(b.counterparty_iban or "")
                and bool(_PAYEE_TEXT.search(PurposePayeeReader.text_key(b.booking_text)))
                and bool((b.purpose or "").strip()))

    @staticmethod
    def text_key(booking_text: str) -> str:
        """the booking text as bare letters ('Gutschrift�berweisung' -> 'gutschriftberweisung')"""
        folded = "".join(c for c in unicodedata.normalize("NFKD", (booking_text or "").lower())
                         if not unicodedata.combining(c))
        return re.sub(r"[^a-z]", "", folded)

    def read(self, b: Booking) -> PurposeName | None:
        if not self.readable(b):
            return None
        return self._known_payee(b) or self._delimited(b) or self._heads.get(b.id)

    # --- rules -----------------------------------------------------------------------------------

    def _known_payee(self, b: Booking) -> PurposeName | None:
        compact, found = "", None
        for word in self.normalizer.normalize(b.purpose).split()[:self.MAX_SCAN_WORDS]:
            compact += word
            if compact in self._known:
                found = self._known[compact]               # the longest match wins: keep going
        if found is None:
            return None
        return PurposeName(found, "known", f"Name aus dem Verwendungszweck gelesen: der Zweck beginnt mit "
                                           f"'{found}', dem Namen anderer Buchungen (Kontoauszug ohne Namensfeld).")

    def _delimited(self, b: Booking) -> PurposeName | None:
        purpose = " ".join(b.purpose.split())
        for pattern, where in _DELIMITERS:
            found = pattern.search(purpose)
            if found and self._name_like(purpose[:found.start()]):
                head = purpose[:found.start()].strip()
                return PurposeName(head, "delimiter", f"Name aus dem Verwendungszweck gelesen: '{head}' steht "
                                                      f"{where} (Kontoauszug ohne Namensfeld).")
        end = self.normalizer.legal_form_end(purpose, self.MAX_NAME_WORDS)
        if end is not None and self._name_like(purpose[:end]):
            head = purpose[:end].strip()
            return PurposeName(head, "delimiter", f"Name aus dem Verwendungszweck gelesen: '{head}' endet mit "
                                                  f"der Rechtsform (Kontoauszug ohne Namensfeld).")
        return None

    def _name_like(self, head: str) -> bool:
        words = head.split()
        return (1 <= len(words) <= self.MAX_NAME_WORDS and any(sum(c.isalpha() for c in w) >= 3 for w in words)
                and bool(self.normalizer.normalize(head)))

    def _common_heads(self, bookings: Iterable[Booking]) -> dict[int, PurposeName]:
        """booking id -> name for groups of unread bookings starting with the same words"""
        groups: dict[tuple[str, ...], list[tuple[Booking, list[str]]]] = defaultdict(list)
        for b in bookings:
            if self._known_payee(b) or self._delimited(b):
                continue
            words = self.normalizer.normalize(b.purpose).split()
            if len(words) >= self.HEAD_WORDS:
                groups[tuple(words[:self.HEAD_WORDS])].append((b, words))
        heads: dict[int, PurposeName] = {}
        for members in groups.values():
            if len(members) < self.MIN_HEAD_BOOKINGS:
                continue
            common = members[0][1][:self.MAX_NAME_WORDS]
            for _, words in members[1:]:
                same = 0
                while same < min(len(common), len(words)) and common[same] == words[same]:
                    same += 1
                common = common[:same]
            spelling = self._spelling(min(members, key=lambda m: m[0].id)[0].purpose, " ".join(common))
            if spelling is None:
                continue
            reason = (f"Name aus dem Verwendungszweck gelesen: '{spelling}' ist der gemeinsame Anfang von "
                      f"{len(members)} Buchungen ohne Namensfeld.")
            for b, _ in members:
                heads[b.id] = PurposeName(spelling, "head", reason)
        return heads

    def _spelling(self, purpose: str, name: str) -> str | None:
        """the shortest start of the purpose (whole words) that normalises to name"""
        words = purpose.split()
        for n in range(1, min(len(words), self.MAX_SCAN_WORDS) + 1):
            if self.normalizer.normalize(" ".join(words[:n])) == name:
                return " ".join(words[:n])
        return None
