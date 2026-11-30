"""Reads Tilgung, Zinsen, Saldo and the service period from the purpose of a Sparkasse loan
installment: 'ReNr. ... Darl.-Leistung 690... Für 01.10.2026 - 30.10.2026 Saldo: 127.155,39-'."""
from __future__ import annotations

import re

from ..core.money import Money
from .german_date import GermanDate
from .loan_details import LoanDetails


class LoanPurposeParser:
    MARKER = "Darl.-Leistung"
    _AMOUNT = r"(\d{1,3}(?:\.\d{3})*,\d{2}[-+]?)"
    _PERIOD = re.compile(r"Für\s+(\d{2}\.\d{2}\.\d{4})\s*-\s*(\d{2}\.\d{2}\.\d{4})")
    _SALDO = re.compile(r"Saldo:\s*" + _AMOUNT)
    _PRINCIPAL = re.compile(r"Tilgung\s+" + _AMOUNT)
    _INTEREST = re.compile(r"Zinsen\s+" + _AMOUNT)

    def parse(self, purpose: str) -> LoanDetails | None:
        """None if the purpose is no loan installment text"""
        if self.MARKER not in purpose:
            return None
        start = end = None
        period = self._PERIOD.search(purpose)
        if period:
            start, _ = GermanDate.parse_lenient(period.group(1))
            end, _ = GermanDate.parse_lenient(period.group(2))
        details = LoanDetails(period_start=start, period_end=end,
                              principal_cents=self._amount(self._PRINCIPAL, purpose),
                              interest_cents=self._amount(self._INTEREST, purpose),
                              balance_cents=self._amount(self._SALDO, purpose))
        if details.principal_cents is None and details.interest_cents is None and details.balance_cents is None:
            return None
        return details

    @staticmethod
    def _amount(pattern: re.Pattern, text: str) -> int | None:
        m = pattern.search(text)
        return Money.parse_cents(m.group(1)) if m else None
