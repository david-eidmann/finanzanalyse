"""Which cards a text names ('karten suche'; other modules call CardSearch(cards).find(text)).

Persons, compared as whole words, case-free and with umlauts folded (core TextFolding: 'Müller' = 'Mueller'):
strong are Vorname Nachname in either order (also with the weitere_vornamen, so 'Muster, Hans Peter' counts),
Vorname with Geburtsname, and every alias; the first name alone is only a weak hit. Accounts: the current or a
former IBAN anywhere in the text (spaces do not matter), strong; the account number together with the bank
code (BLZ; both also taken from a German IBAN of the card), strong; the account number alone (5 digits or
more), weak. Each card is reported once, with its strongest reason. A hit whose words also match another card
(two persons of the same name) is marked ambiguous on both."""
from __future__ import annotations

import re
from collections import defaultdict

from ..banking.iban import Iban
from ..core.text_folding import TextFolding
from .card import Card
from .card_match import CardMatch
from .word_grams import WordGrams


class CardSearch:
    MIN_ACCOUNT_DIGITS = 5

    def __init__(self, cards: list[Card]):
        self.cards = cards

    def find(self, text: str) -> list[CardMatch]:
        words = self._words(text)
        grams = WordGrams(words)
        compact = re.sub(r"\s+", "", text).upper()
        numbers = {n.lstrip("0") or "0" for n in re.findall(r"\d+", text)}
        found = []
        for card in self.cards:
            match = self._person(card, grams) if card.kind == "person" else self._account(card, compact, numbers)
            if match is not None:
                found.append(match)
        self._mark_ambiguous(found)
        found.sort(key=lambda m: (m.strength != CardMatch.STRONG, m.card.kind != "person", m.card.key))
        return found

    @staticmethod
    def _words(text: str) -> tuple[str, ...]:
        return tuple(re.findall(r"\w+", TextFolding.key(text or "")))

    def _person(self, card: Card, grams: WordGrams) -> CardMatch | None:
        first, last = self._words(card.get("vorname")), self._words(card.get("nachname"))
        middle, birth = self._words(card.get("weitere_vornamen")), self._words(card.get("geburtsname"))
        strong = []
        if first and last:
            strong += [(first + middle + last, "Vor- und Nachname"), (first + last, "Vor- und Nachname"),
                       (last + first + middle, "Nachname, Vorname"), (last + first, "Nachname, Vorname")]
        if first and birth:
            strong += [(first + birth, "Vorname und Geburtsname"), (birth + first, "Geburtsname, Vorname")]
        for alias in card.get("aliase") or []:
            strong.append((self._words(alias), f"Alias {alias!r}"))
        for words, reason in strong:
            if words and grams.has(words):
                return CardMatch(card, reason, CardMatch.STRONG, " ".join(words))
        if first and grams.has(first):
            return CardMatch(card, "nur Vorname", CardMatch.WEAK, " ".join(first))
        return None

    def _account(self, card: Card, compact: str, numbers: set[str]) -> CardMatch | None:
        for iban in card.ibans():
            if iban in compact:
                reason = "IBAN" if iban == card.get("iban") else "alte IBAN"
                return CardMatch(card, reason, CardMatch.STRONG, iban)
        pairs = self._number_pairs(card)
        for number, code in pairs:
            if number in numbers and code in numbers:
                return CardMatch(card, "Kontonummer mit BLZ", CardMatch.STRONG, f"{number} / {code}")
        for number, _code in pairs:
            if len(number) >= self.MIN_ACCOUNT_DIGITS and number in numbers:
                return CardMatch(card, "nur Kontonummer", CardMatch.WEAK, number)
        return None

    @staticmethod
    def _number_pairs(card: Card) -> list[tuple[str, str | None]]:
        """(account number without leading zeros, BLZ) of the card's own fields and of each German IBAN"""
        pairs = []
        if card.get("kontonummer"):
            pairs.append((card.get("kontonummer").lstrip("0") or "0", card.get("blz")))
        for iban in card.ibans():
            number = Iban.german_account_number(iban)
            if number:
                pairs.append((number, Iban.german_bank_code(iban)))
        return list(dict.fromkeys(pairs))

    @staticmethod
    def _mark_ambiguous(found: list[CardMatch]) -> None:
        by_words = defaultdict(list)
        for match in found:
            by_words[(match.card.kind, match.found)].append(match)
        for matches in by_words.values():
            if len(matches) > 1:
                for match in matches:
                    match.ambiguous = True

