"""First pass of the counterparty resolution: the special cases that one booking decides alone, in
this order (docs: CounterpartyResolver):
  1. transfer to or from an own account      own:<account id>
  2. security booking on a clearing account  wkn:<WKN>         (purpose names a WKN, no counterparty)
  3. no name and no real IBAN (PDF statements print the payee at the start of the purpose):
     a name read from the purpose (PurposePayeeReader) classifies the booking as if it stood in the
     name field; else a creditor id makes it an ordinary payee; else the bank itself
                                             bank:<booking text>
  4. an intermediary of the catalog          via:<key>:<merchant>, or int:<key> if the merchant is unknown
Everything else becomes the facts of an ordinary payee (creditor id, IBAN, normalised name)."""
from __future__ import annotations

import dataclasses
import re
from collections.abc import Mapping

from .booking import Booking
from .booking_facts import BookingFacts
from .intermediary_catalog import IntermediaryCatalog
from .name_normalizer import NameNormalizer
from .purpose_name import PurposeName
from .purpose_payee_reader import PurposePayeeReader

_WKN = re.compile(r"\bWKN:?\s*([A-Z0-9]{6})\b")
_REAL_IBAN = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$")


class BookingClassifier:
    def __init__(self, normalizer: NameNormalizer, catalog: IntermediaryCatalog,
                 own_account_names: Mapping[int, str] | None = None, reader: PurposePayeeReader | None = None):
        self.normalizer = normalizer
        self.catalog = catalog
        self.own_account_names = dict(own_account_names or {})
        self.reader = reader

    def classify(self, b: Booking) -> BookingFacts:
        if b.transfer_account_id is not None:
            return self._own(b)
        wkn = _WKN.search(b.purpose or "")
        if wkn and not b.counterparty_name:
            return self._security(b, wkn)
        if not b.counterparty_name and not self._real_iban(b.counterparty_iban):
            read = self.reader.read(b) if self.reader is not None else None
            if read is not None:
                return self._read_from_purpose(b, read)
            if b.creditor_id:
                return self._creditor_only(b)
            return self._bank(b)
        intermediary = self.catalog.find(b)
        if intermediary is not None:
            return self._intermediary(b, intermediary)
        return self._payee(b)

    @staticmethod
    def usable_iban(iban: str | None) -> str | None:
        """an IBAN or account number that identifies something (not empty, not only zeros)"""
        return iban if iban and iban.strip("0") else None

    @staticmethod
    def _real_iban(iban: str | None) -> bool:
        return bool(iban and _REAL_IBAN.match(iban))

    def _read_from_purpose(self, b: Booking, read: PurposeName) -> BookingFacts:
        """classified as if the name read from the purpose stood in the name field"""
        facts = self.classify(dataclasses.replace(b, counterparty_name=read.spelling))
        return dataclasses.replace(facts, booking=b, reasons=(read.reason, *facts.reasons))

    def _creditor_only(self, b: Booking) -> BookingFacts:
        facts = self._payee(b)
        return dataclasses.replace(facts, reasons=(f"Kein Name, aber Gläubiger-ID {b.creditor_id}: Lastschrift eines "
                                                   f"Gläubigers, keine Buchung der Bank.",))

    def _own(self, b: Booking) -> BookingFacts:
        name = self.own_account_names.get(b.transfer_account_id) or "Eigenes Konto"
        return BookingFacts(b, (f"Umbuchung zwischen eigenen Konten (Gegenkonto {b.transfer_account_id}).",),
                            key=f"own:{b.transfer_account_id}", basis="own_account", spelling=name, fixed_name=name)

    @staticmethod
    def _security(b: Booking, wkn: re.Match) -> BookingFacts:
        after = " ".join(b.purpose[wkn.end():].split())
        before = " ".join(b.purpose[:wkn.start()].split())
        name = after or before or wkn.group(1)
        return BookingFacts(b, (f"Wertpapierbuchung ohne Gegenpartei, Verwendungszweck nennt WKN {wkn.group(1)}.",),
                            key=f"wkn:{wkn.group(1)}", basis="security", spelling=name)

    @staticmethod
    def _bank(b: Booking) -> BookingFacts:
        text = " ".join(re.sub(r"[^\w]+", " ", b.booking_text.lower()).split()) or "sonstiges"
        name = f"Bank ({b.booking_text.strip().capitalize()})" if b.booking_text.strip() else "Bank"
        return BookingFacts(b, (f"Weder Name noch IBAN der Gegenpartei: Buchung der Bank selbst "
                                f"(Buchungstext '{b.booking_text}').",),
                            key=f"bank:{text}", basis="bank", spelling=name, fixed_name=name)

    def _intermediary(self, b: Booking, intermediary) -> BookingFacts:
        seen = f"Zahlungsdienst {intermediary.label} erkannt an {intermediary.recognition(b)}."
        match = intermediary.merchant(b)
        if match is None:
            return BookingFacts(b, (seen, "Der Händler dahinter ist nicht lesbar."), key=f"int:{intermediary.key}",
                                basis="intermediary", spelling=intermediary.unresolved_name,
                                fixed_name=intermediary.unresolved_name, via=intermediary.label, resolved=False)
        merchant = self.normalizer.normalize(match.spelling)
        return BookingFacts(b, (seen, f"Händler '{match.spelling}' aus {match.source} gelesen, "
                                      f"normalisiert '{merchant}'."),
                            key=f"via:{intermediary.key}:{merchant}", basis="intermediary", spelling=match.spelling,
                            fixed_name=match.name, via=intermediary.label)

    def _payee(self, b: Booking) -> BookingFacts:
        name = self.normalizer.normalize(b.counterparty_name) if b.counterparty_name else ""
        return BookingFacts(b, (), spelling=b.counterparty_name, creditor_id=b.creditor_id,
                            iban=self.usable_iban(b.counterparty_iban), name=name)
