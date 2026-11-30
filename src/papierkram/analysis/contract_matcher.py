"""Which Akte a booking belongs to, through the [[zahlungsempfaenger]] blocks of the Akten (AkteRecord.payees).

The booking side's creditor ids and IBANs are the booking's own fields PLUS those in the key and aliases
of its resolved Counterparty ('cid:...', 'iban:...'): an old PDF booking without ids is known by the ids
of the payee it was merged with. Per payee block the strongest identifier BOTH sides carry decides:
creditor id > IBAN (block's value among the booking side's = match, otherwise no match) > mandate reference
(equal = match, different = no match); only without any of them the name pattern (case-insensitive regex
search in the bank's name and in the resolved counterparty name). A name hit therefore never overrides a
differing creditor id or IBAN - two companies of one insurance group share the name stem. When the block
also names a mandate and the booking carries one, it must be equal as well (one creditor, two contracts).
Ambiguous name: a name hit alone (no creditor id and no IBAN on the booking side) does not link when the
block names a creditor id or IBAN and its pattern also fits another counterparty of the run whose ids are
all different from the block's - an unlinked booking is better than a wrong one. A block with only a
name pattern is never ambiguous.
Several Akten matching one booking: the strongest identifier wins, then the Akte key."""
from __future__ import annotations

import re
from collections.abc import Iterable

from ..contracts.akte_record import AkteRecord
from ..contracts.payee import Payee
from .analysis_error import AnalysisError
from .booking import Booking
from .counterparty import Counterparty


class ContractMatcher:
    STRENGTH = {"creditor_id": 4, "iban": 3, "mandate": 2, "name": 1}

    def __init__(self, akten: Iterable[AkteRecord], counterparties: Iterable[Counterparty] = ()):
        """counterparties: those of the run, to find name patterns that also fit a payee with other ids"""
        identified = [(cp.name, self._ids(cp)) for cp in set(counterparties)]
        self._payees: list[tuple[str, Payee, re.Pattern | None, bool]] = []
        for record in akten:
            for payee in record.payees:
                pattern = self._pattern(record.akte_key, payee)
                self._payees.append((record.akte_key, payee, pattern, self._ambiguous(payee, pattern, identified)))

    def match(self, booking: Booking, counterparty: Counterparty | None = None) -> str | None:
        """the akte_key of the booking, None without a match"""
        best: tuple[int, str] | None = None
        for akte_key, payee, pattern, ambiguous in self._payees:
            strength = self._strength(booking, counterparty, payee, pattern, ambiguous)
            if strength and (best is None or (-strength, akte_key) < (-best[0], best[1])):
                best = (strength, akte_key)
        return best[1] if best else None

    def matches(self, entries: Iterable[tuple[Booking, Counterparty]]) -> dict[int, str]:
        """booking id -> akte_key for every booking that matches an Akte"""
        result = {}
        for booking, counterparty in entries:
            key = self.match(booking, counterparty)
            if key is not None:
                result[booking.id] = key
        return result

    def _strength(self, b: Booking, cp: Counterparty | None, payee: Payee, pattern: re.Pattern | None,
                  ambiguous: bool) -> int:
        mandate_conflict = bool(payee.mandate_reference and b.mandate_reference
                                and payee.mandate_reference.strip() != b.mandate_reference)
        any_id = False
        for kind, block_value, own_value in (("creditor_id", payee.creditor_id, b.creditor_id),
                                             ("iban", payee.iban, b.counterparty_iban)):
            known = self._known(kind, own_value, cp)
            any_id = any_id or bool(known)
            if block_value and known:
                ok = self._norm(block_value) in known
                return self.STRENGTH[kind] if ok and not mandate_conflict else 0
        if payee.mandate_reference and b.mandate_reference:
            return 0 if mandate_conflict else self.STRENGTH["mandate"]
        if pattern is None or (ambiguous and not any_id):
            return 0
        names = (b.counterparty_name, cp.name if cp else "")
        return self.STRENGTH["name"] if any(n and pattern.search(n) for n in names) else 0

    @classmethod
    def _ambiguous(cls, payee: Payee, pattern: re.Pattern | None,
                   identified: list[tuple[str, set[str]]]) -> bool:
        """the block names a creditor id or IBAN and its name pattern also fits a counterparty that has ids,
        none of them the block's: the name alone cannot tell the two payees apart"""
        own = {cls._norm(v) for v in (payee.creditor_id, payee.iban) if v}
        if pattern is None or not own:
            return False
        return any(ids and not ids & own and name and pattern.search(name) for name, ids in identified)

    @classmethod
    def _ids(cls, cp: Counterparty) -> set[str]:
        return cls._known("creditor_id", None, cp) | cls._known("iban", None, cp)

    _PREFIX = {"creditor_id": "cid:", "iban": "iban:"}

    @classmethod
    def _known(cls, kind: str, own_value: str | None, cp: Counterparty | None) -> set[str]:
        """the booking side's values of one identifier kind: the booking's field and its counterparty's keys"""
        known = {cls._norm(own_value)} if own_value else set()
        if cp is not None:
            prefix = cls._PREFIX[kind]
            known |= {cls._norm(k[len(prefix):]) for k in (cp.key, *cp.aliases) if k.startswith(prefix)}
        return known

    @staticmethod
    def _norm(value: str) -> str:
        return value.replace(" ", "").upper()

    @staticmethod
    def _pattern(akte_key: str, payee: Payee) -> re.Pattern | None:
        if not payee.name_pattern:
            return None
        try:
            return re.compile(payee.name_pattern, re.IGNORECASE)
        except re.error as e:
            raise AnalysisError(f"Akte {akte_key}: Namensmuster {payee.name_pattern!r} ist kein gültiger "
                                f"regulärer Ausdruck ({e})") from None
