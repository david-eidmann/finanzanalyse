"""Next regular cancellation date and the last day to cancel, from a ContractTerm.

Rules (docs/akten.md, "Fristen"):
- term ends: E0 = first_term_end; with renewal R each further term ends at
  (E0 + 1 day) + k*R - 1 day (computed from E0, so month ends do not drift);
- last day to cancel to a term end E: (E + 1 day) - notice - 1 day. '1 Monat' before a term ending
  31.12. gives 30.11., '3 Monate' gives 30.09. (§ 188 BGB counted back from the end of the term);
- the first term end whose last day is today or later is the answer;
- 'unbefristet': after the first term the contract can be cancelled any day, it then ends
  notice after the day of cancellation; 'keine': only the first term end counts.
Special cancellation rights (e.g. after a premium increase) are not computed: they are dated notes
in akte.toml ([[termin]]) because their trigger is a letter, not the contract term."""
from __future__ import annotations

import datetime as dt

from .cancellation_deadline import CancellationDeadline
from .contract_term import ContractTerm
from .period import Period

_DAY = dt.timedelta(days=1)


class DeadlineCalculator:
    MAX_TERMS = 1200  # 100 years of monthly renewals; more means a broken term

    def next_deadline(self, term: ContractTerm, today: dt.date) -> CancellationDeadline | None:
        """None when the term is not known well enough (no first term end or no notice period),
        or when a fixed-term contract can no longer be cancelled"""
        if term.first_term_end is None or term.notice is None:
            return None
        first = self._deadline(term.first_term_end, term.notice)
        if first.last_day >= today:
            return first
        if term.renewal_kind == ContractTerm.OPEN_ENDED:
            end = term.notice.after(today + _DAY) - _DAY
            return CancellationDeadline(term_end=max(end, term.first_term_end), last_day=today, anytime=True)
        if term.renewal_kind != ContractTerm.RENEWS:
            return None
        base = term.first_term_end + _DAY
        for k in range(1, self.MAX_TERMS):
            end = Period(months=k * term.renewal.months).after(base) - _DAY
            candidate = self._deadline(end, term.notice)
            if candidate.last_day >= today:
                return candidate
        raise ValueError(f"no cancellation deadline within {self.MAX_TERMS} terms: {term}")

    def term_ends(self, term: ContractTerm, until: dt.date) -> list[dt.date]:
        """all term ends from the first up to 'until' (for overviews and tests)"""
        if term.first_term_end is None:
            return []
        ends = [term.first_term_end]
        if term.renewal_kind == ContractTerm.RENEWS:
            base = term.first_term_end + _DAY
            k = 1
            while (end := Period(months=k * term.renewal.months).after(base) - _DAY) <= until:
                ends.append(end)
                k += 1
        return [e for e in ends if e <= until]

    @staticmethod
    def _deadline(term_end: dt.date, notice: Period) -> CancellationDeadline:
        return CancellationDeadline(term_end=term_end, last_day=notice.before(term_end + _DAY) - _DAY)
