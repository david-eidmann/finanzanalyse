"""Term of a contract as akte.toml states it (all parts optional: unknown = None).

first_term_end is the last covered day of the first term (inclusive): insurance papers saying
'Ablauf 01.01.2022 0 Uhr' mean first_term_end = 2021-12-31."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from .period import Period


@dataclass(frozen=True)
class ContractTerm:
    RENEWS = "verlaengerung"      # renews by 'renewal' unless cancelled in time
    OPEN_ENDED = "unbefristet"    # after the first term cancellable at any time
    FIXED = "keine"               # ends after the first term by itself
    RENEWAL_KINDS = (RENEWS, OPEN_ENDED, FIXED)

    start: dt.date | None = None
    first_term_end: dt.date | None = None
    renewal_kind: str | None = None
    renewal: Period | None = None          # months, only with RENEWS
    notice: Period | None = None
    notice_text: str | None = None
    end_date: dt.date | None = None        # set when cancelled or ended

    def __post_init__(self):
        if self.renewal_kind is not None and self.renewal_kind not in self.RENEWAL_KINDS:
            raise ValueError(f"renewal_kind {self.renewal_kind!r}")
        if (self.renewal_kind == self.RENEWS) != (self.renewal is not None):
            raise ValueError("a renewal period belongs to renewal_kind 'verlaengerung' and only there")
        if self.renewal is not None and not (self.renewal.is_months and self.renewal.months > 0):
            raise ValueError(f"renewal must be whole months, got {self.renewal}")
        if self.start and self.first_term_end and self.first_term_end < self.start:
            raise ValueError(f"first_term_end {self.first_term_end} before start {self.start}")

    def renewal_text(self) -> str:
        if self.renewal_kind == self.RENEWS:
            return f"verlängert sich um {self.renewal.text()}"
        return {self.OPEN_ENDED: "danach unbefristet", self.FIXED: "endet danach"}.get(self.renewal_kind, "")
