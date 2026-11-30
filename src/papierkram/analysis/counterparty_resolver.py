"""Gives every booking one stable Counterparty, deterministic and explainable.

Order of the rules (first match decides):
  1. transfer between own accounts         own:<account id>            basis own_account
  2. security booking without counterparty wkn:<WKN>                   basis security
  3. neither name nor real IBAN: a name read from the purpose (PurposePayeeReader: known payee,
     layout delimiter, common head) or a creditor id make it an ordinary payee (4./5.), otherwise
                                           bank:<booking text>         basis bank
  4. intermediary of the catalog           via:<key>:<merchant>        basis intermediary
                                           int:<key> (merchant unreadable, resolved=False)
  5. ordinary payee, united over shared creditor id / IBAN / name (PayeeGrouping)
                                           cid:<id> > iban:<IBAN> > name:<normalised name>
The bookings given to the constructor form the knowledge (also of the payee names read from purposes); resolve() of another booking uses it
without changing it."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping

from .booking import Booking
from .booking_classifier import BookingClassifier
from .booking_facts import BookingFacts
from .counterparty import Counterparty
from .display_name_chooser import DisplayNameChooser
from .intermediary_catalog import IntermediaryCatalog
from .name_normalizer import NameNormalizer
from .name_similarity import NameSimilarity
from .payee_grouping import PayeeGrouping
from .purpose_payee_reader import PurposePayeeReader


class CounterpartyResolver:
    def __init__(self, bookings: Iterable[Booking], catalog: IntermediaryCatalog | None = None,
                 own_account_names: Mapping[int, str] | None = None):
        normalizer = NameNormalizer()
        bookings = list(bookings)
        self._chooser = DisplayNameChooser(normalizer)
        self._classifier = BookingClassifier(normalizer, catalog or IntermediaryCatalog.default(), own_account_names,
                                             PurposePayeeReader(bookings, normalizer))
        self._facts: dict[Booking, BookingFacts] = {b: self._classifier.classify(b) for b in bookings}
        self._payees = PayeeGrouping(self._facts.values(), normalizer, NameSimilarity(), self._chooser)
        by_key: dict[str, list[BookingFacts]] = defaultdict(list)
        for f in self._facts.values():
            if f.fixed:
                by_key[f.key].append(f)
        self._canonical = self._blank_free_keys(by_key)
        merged: dict[str, list[BookingFacts]] = defaultdict(list)
        for key, facts in by_key.items():
            merged[self._canonical[key]].extend(facts)
        self._fixed = {key: self._fixed_counterparty(key, facts) for key, facts in merged.items()}

    def resolve(self, booking: Booking) -> Counterparty:
        f = self._facts_of(booking)
        if f.fixed:
            return self._fixed.get(self._canonical.get(f.key, f.key)) or self._fixed_counterparty(f.key, [f])
        return self._payees.resolve(f)

    def counterparties(self) -> list[Counterparty]:
        """every counterparty of the bookings given to the constructor, sorted by key"""
        return sorted([*self._fixed.values(), *self._payees.counterparties()], key=lambda cp: cp.key)

    def explain(self, booking: Booking) -> list[str]:
        """German lines: which facts decided the identity of this booking's counterparty"""
        f = self._facts_of(booking)
        lines = list(f.reasons)
        if not f.fixed:
            lines += self._payees.explain(f)
        cp = self.resolve(booking)
        via = f", über {cp.via}" if cp.via else ""
        lines.append(f"Ergebnis: '{cp.name}' ({cp.key}{via}).")
        return lines

    def _facts_of(self, booking: Booking) -> BookingFacts:
        f = self._facts.get(booking)
        return f if f is not None else self._classifier.classify(booking)

    @staticmethod
    def _blank_free_keys(by_key: Mapping[str, list[BookingFacts]]) -> dict[str, str]:
        """key -> canonical key: keys that differ only in blanks are one (a merchant read from a PDF
        statement, whose line wraps put blanks into words: 'eB ay'); the most frequent spelling wins"""
        spellings: dict[str, list[str]] = defaultdict(list)
        for key in by_key:
            spellings[key.replace(" ", "")].append(key)
        return {key: min(keys, key=lambda k: (-len(by_key[k]), k)) for keys in spellings.values() for key in keys}

    def _fixed_counterparty(self, key: str, facts: list[BookingFacts]) -> Counterparty:
        first = facts[0]
        named = Counter(f.fixed_name for f in facts if f.fixed_name)
        spellings = Counter(f.spelling for f in facts if f.spelling)
        if named:
            name = min(named.items(), key=lambda item: (-item[1], item[0]))[0]
        elif first.basis == "security":
            name = min(spellings.items(), key=lambda item: (-item[1], item[0]))[0]
        else:
            name = self._chooser.choose(spellings) or key.split(":")[-1]
        return Counterparty(key=key, name=name, basis=first.basis, via=first.via,
                            resolved=all(f.resolved for f in facts))
